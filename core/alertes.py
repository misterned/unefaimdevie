"""
Alertes envoyées à l'administrateur du site (NOTIFICATION_ADMIN_EMAIL) :
nouveau commentaire à modérer, nouvel abonné à la newsletter.

Une alerte qui ne part pas (SMTP indisponible…) est journalisée sans bloquer le visiteur.
"""
import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone
from django.utils.text import Truncator

from core.models_email import EmailSubscriber

logger = logging.getLogger(__name__)


def _alerter(sujet, texte, repondre_a=None):
    destinataire = getattr(settings, "NOTIFICATION_ADMIN_EMAIL", "")
    if not destinataire:
        return False
    email = EmailMessage(
        f"[Une faim de vie] {sujet}", texte, settings.DEFAULT_FROM_EMAIL, [destinataire],
        reply_to=[repondre_a] if repondre_a else None,
    )
    try:
        return bool(email.send())
    except Exception:
        logger.exception("Alerte administrateur non envoyée : %s", sujet)
        return False


def alerter_nouveau_commentaire(commentaire):
    article = commentaire.post
    auteur = commentaire.author_name or "Anonyme"
    if commentaire.author_email:
        auteur += f" <{commentaire.author_email}>"
    reponse = ""
    if commentaire.parent:
        reponse = (
            f"En réponse à {commentaire.parent.display_author} :\n"
            f"« {Truncator(commentaire.parent.content).chars(200)} »\n\n"
        )
    texte = (
        f"Nouveau commentaire en attente de validation sur « {article.title} ».\n\n"
        f"Auteur : {auteur}\n"
        f"Date : {timezone.localtime(commentaire.created_at):%d/%m/%Y %H:%M}\n\n"
        f"{reponse}"
        f"{commentaire.content}\n\n"
        f"Valider ou rejeter : {settings.SITE_URL}{reverse('moderation-comments')}\n"
        f"Article : {settings.SITE_URL}{article.get_absolute_url()}\n"
    )
    return _alerter(f"Commentaire à valider : {article.title}", texte,
                    repondre_a=commentaire.author_email or None)


def alerter_nouvel_abonne(email):
    total = EmailSubscriber.objects.filter(subscribed=True).count()
    texte = (
        f"Nouvelle inscription à la newsletter : {email}\n\n"
        f"Nombre d'abonnés : {total}\n"
        f"Liste des abonnés : {settings.SITE_URL}/admin/core/emailsubscriber/\n"
    )
    return _alerter(f"Nouvel abonné à la newsletter : {email}", texte)
