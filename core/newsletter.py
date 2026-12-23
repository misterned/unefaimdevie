"""
Newsletter hebdomadaire : un récapitulatif des articles publiés depuis le dernier envoi,
chacun avec sa photo et son résumé (rédigé par l'IA si l'animateur ne l'a pas écrit).

Le créneau d'envoi (par défaut le vendredi à 18 h, heure de Paris) se règle avec les
variables d'environnement NEWSLETTER_JOUR (0 = lundi … 6 = dimanche) et NEWSLETTER_HEURE.
La commande `envoyer_newsletter`, lancée toutes les heures par deploy/azure/startup.sh,
envoie la newsletter une fois le créneau de la semaine passé ; le journal NewsletterEnvoi
(créneau unique) garantit qu'elle ne part qu'une fois par semaine, même après un redémarrage.
"""
import logging
import os
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from core.models import Parcours, Post
from core.models_email import EmailSubscriber, NewsletterEnvoi
from core.summarize import extrait_article, resumer_article

logger = logging.getLogger(__name__)

SEL_DESINSCRIPTION = "newsletter-desinscription"
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


# ---------------------------------------------------------------- liens et articles

def _absolue(url):
    if url and url.startswith("/"):
        return f"{settings.SITE_URL}{url}"
    return url or ""


def lien_desinscription(email):
    jeton = signing.dumps(email, salt=SEL_DESINSCRIPTION)
    return _absolue(reverse("email-desinscription", args=[jeton]))


def email_du_jeton(jeton):
    """Adresse contenue dans un jeton de désinscription, ou None s'il est invalide."""
    try:
        return signing.loads(jeton, salt=SEL_DESINSCRIPTION)
    except signing.BadSignature:
        return None


def article_depuis_post(post):
    """Données d'un article utilisées par le gabarit d'email."""
    return {
        "titre": post.title,
        "url": _absolue(post.get_absolute_url()),
        "image_url": _absolue(post.image.url) if post.image else "",
        "categorie": post.category.nom if post.category else "",
        "body": post.body,
        "resume": post.resume,
    }


def articles_en_attente():
    """Articles publiés qui ne sont encore partis dans aucune newsletter."""
    return list(
        Post.objects.filter(status=Post.Status.PUBLISHED, newsletter_envoyee_le__isnull=True)
        .select_related("category")
        .order_by("created_at")
    )


def completer_resume(post):
    """Rédige et enregistre le résumé d'un article qui n'en a pas. Renvoie True si rédigé."""
    if post.resume.strip():
        return False
    resume = resumer_article(post.title, post.body)
    if not resume:
        return False
    post.resume = resume.texte
    Post.objects.filter(pk=post.pk).update(resume=resume.texte)
    return True


# ---------------------------------------------------------------- email

def construire_newsletter(articles, lien_desinscription_=None, date=None):
    """Renvoie (sujet, texte, html). `articles` : liste de dicts (voir article_depuis_post)."""
    date = timezone.localtime(date) if date else timezone.localtime()
    articles = [
        {**a, "resume": (a.get("resume") or "").strip() or extrait_article(a.get("body", ""))}
        for a in articles
    ]
    if len(articles) == 1:
        sujet = f"Cette semaine au Croisic : {articles[0]['titre']}"
    else:
        sujet = (f"Cette semaine au Croisic : {articles[0]['titre']} "
                 f"et {len(articles) - 1} autre{'s' if len(articles) > 2 else ''} article"
                 f"{'s' if len(articles) > 2 else ''}")
    contexte = {
        "articles": articles,
        "date": f"{date.day} {MOIS[date.month - 1]} {date.year}",
        "site_url": settings.SITE_URL,
        "logo_url": f"{settings.SITE_URL}/static/core/images/logo.png",
        "lien_desinscription": lien_desinscription_ or _absolue(reverse("email-unsubscribe")),
        "carte_url": _absolue(reverse("carte")),
        "jeux": [{"titre": j.titre, "url": _absolue(j.get_absolute_url())}
                 for j in Parcours.objects.filter(publie=True)],
    }
    texte = render_to_string("emails/newsletter.txt", contexte)
    html = render_to_string("emails/newsletter.html", contexte)
    return sujet, texte, html


def _email(destinataire, articles, connection=None):
    lien = lien_desinscription(destinataire)
    sujet, texte, html = construire_newsletter(articles, lien)
    email = EmailMultiAlternatives(
        sujet, texte, settings.DEFAULT_FROM_EMAIL, [destinataire], connection=connection,
        # Désinscription en un clic depuis Gmail, Yahoo, Outlook…
        headers={"List-Unsubscribe": f"<{lien}>",
                 "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
    )
    email.attach_alternative(html, "text/html")
    return email


# ---------------------------------------------------------------- envoi

def creneau_de_la_semaine(maintenant=None):
    """Date et heure (Paris) de l'envoi prévu cette semaine."""
    maintenant = timezone.localtime(maintenant)
    jour = int(os.environ.get("NEWSLETTER_JOUR", "4"))
    heure = int(os.environ.get("NEWSLETTER_HEURE", "18"))
    lundi = maintenant - timedelta(days=maintenant.weekday())
    return (lundi + timedelta(days=jour)).replace(hour=heure, minute=0, second=0, microsecond=0)


def envoyer_newsletter(maintenant=None, forcer=False):
    """Envoie la newsletter si le créneau de la semaine est passé (ou si `forcer`).

    Renvoie un message décrivant ce qui a été fait.
    """
    maintenant = timezone.localtime(maintenant)
    creneau = creneau_de_la_semaine(maintenant)
    if forcer:
        cle = f"manuel-{maintenant:%Y-%m-%d-%H%M%S}"
    else:
        if maintenant < creneau:
            return f"Pas encore l'heure (prochain envoi : {creneau:%d/%m/%Y %H:%M})."
        annee, semaine, _ = creneau.isocalendar()
        cle = f"{annee}-S{semaine:02d}"

    try:
        with transaction.atomic():
            envoi = NewsletterEnvoi.objects.create(creneau=cle)
    except IntegrityError:
        return f"Newsletter {cle} déjà envoyée."

    posts = articles_en_attente()
    if not posts:
        return f"Newsletter {cle} : aucun nouvel article, rien à envoyer."

    for post in posts:
        try:
            completer_resume(post)
        except Exception:
            logger.exception("Résumé IA impossible pour l'article %s", post.pk)
    articles = [article_depuis_post(p) for p in posts]

    destinataires = list(
        EmailSubscriber.objects.filter(subscribed=True).values_list("email", flat=True)
    )
    envoyes = 0
    with get_connection() as connection:
        for destinataire in destinataires:
            try:
                envoyes += _email(destinataire, articles, connection).send()
            except Exception as e:
                logger.error("Erreur d'envoi de la newsletter à un abonné : %s", e)

    Post.objects.filter(pk__in=[p.pk for p in posts]).update(newsletter_envoyee_le=timezone.now())
    envoi.nb_articles, envoi.nb_destinataires = len(posts), envoyes
    envoi.save(update_fields=["nb_articles", "nb_destinataires"])
    message = (f"Newsletter {cle} : {len(posts)} article(s) envoyé(s) à "
               f"{envoyes}/{len(destinataires)} abonné(s).")
    logger.info(message)
    return message


def envoyer_essai(destinataire, articles):
    """Envoie la newsletter à une seule adresse, pour vérifier le rendu (rien n'est marqué)."""
    email = _email(destinataire, articles)
    email.subject = f"[ESSAI] {email.subject}"
    return email.send()
