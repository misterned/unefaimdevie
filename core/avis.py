"""
Avis de réponse : quand une réponse est validée, les auteurs du fil qui ont laissé leur
email sont prévenus (l'auteur du commentaire visé et celui du commentaire de départ).

Chaque réponse ne prévient qu'une fois (Comment.reponse_avisee_le). Personne n'est prévenu
de sa propre réponse. Un lien signé, dans chaque email, arrête ces avis pour l'adresse.
"""
import logging

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone
from django.utils.text import Truncator

from .models import Comment, RefusAvis

logger = logging.getLogger(__name__)

SEL = "avis-reponses"


def lien_arret(email):
    jeton = signing.dumps(email.lower(), salt=SEL)
    return f"{settings.SITE_URL}{reverse('avis-arret', args=[jeton])}"


def email_du_jeton(jeton):
    try:
        return signing.loads(jeton, salt=SEL)
    except signing.BadSignature:
        return None


def _parents(reponse):
    """Commentaire visé puis commentaire de départ du fil (sans doublon ni absent)."""
    tous, courant, vus = [], reponse, {reponse.pk}
    while courant.parent_id and courant.parent_id not in vus:
        vus.add(courant.parent_id)
        courant = Comment.objects.filter(pk=courant.parent_id).first()
        if courant is None:
            break
        tous.append(courant)
    if len(tous) > 2:
        tous = [tous[0], tous[-1]]
    return tous


def destinataires(reponse):
    """[(email, commentaire de cette personne)] à prévenir de `reponse`."""
    exclus = {reponse.author_email.lower()} if reponse.author_email else set()
    refus = set(RefusAvis.objects.values_list("email", flat=True))
    retenus = []
    for commentaire in _parents(reponse):
        email = (commentaire.author_email or "").strip().lower()
        if (not email or email in exclus or email in refus
                or commentaire.status != Comment.Status.APPROVED):
            continue
        exclus.add(email)
        retenus.append((email, commentaire))
    return retenus


def _message(reponse, email, commentaire):
    article = reponse.post
    lien = f"{settings.SITE_URL}{article.get_absolute_url()}#commentaire-{reponse.pk}"
    arret = lien_arret(email)
    texte = (
        f"Bonjour {commentaire.display_author},\n\n"
        f"{reponse.display_author} a répondu à votre commentaire sur « {article.title} » :\n\n"
        f"« {Truncator(reponse.content).chars(400)} »\n\n"
        f"Lire la réponse et y répondre : {lien}\n\n"
        f"Votre commentaire :\n« {Truncator(commentaire.content).chars(200)} »\n\n"
        "-- \n"
        "Une faim de vie au Croisic\n"
        "Vous recevez cet email car vous avez laissé votre adresse en commentant.\n"
        f"Ne plus être prévenu des réponses : {arret}\n"
    )
    return EmailMessage(
        f"{reponse.display_author} vous a répondu sur Une faim de vie", texte,
        settings.DEFAULT_FROM_EMAIL, [email],
        headers={"List-Unsubscribe": f"<{arret}>",
                 "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"},
    )


def aviser_reponse(pk):
    """Prévient les auteurs du fil de la réponse `pk`. Renvoie le nombre d'emails partis."""
    # Le marquage d'abord : deux validations simultanées n'envoient pas deux fois.
    if not Comment.objects.filter(pk=pk, status=Comment.Status.APPROVED,
                                  parent__isnull=False, reponse_avisee_le__isnull=True
                                  ).update(reponse_avisee_le=timezone.now()):
        return 0
    reponse = Comment.objects.select_related("post", "author").get(pk=pk)
    envoyes = 0
    for email, commentaire in destinataires(reponse):
        try:
            envoyes += _message(reponse, email, commentaire).send()
        except Exception:
            logger.exception("Avis de réponse non envoyé (commentaire %s)", pk)
    return envoyes
