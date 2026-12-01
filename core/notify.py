import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.utils.html import escape

from core.models_email import EmailSubscriber

logger = logging.getLogger(__name__)


def notify_new_post(post):
    """Envoie un email à chaque abonné, séparément (aucun abonné ne voit l'adresse des autres)."""
    subject = f"[Une faim de vie au Croisic] Nouvel article : {post.title}"
    url = f"{settings.SITE_URL}{post.get_absolute_url()}"
    message = (
        "Un nouvel article vient d'être publié sur une faim de vie au Croisic : "
        f"{post.title}\n\nLire l'article : {url}"
    )
    html_message = (
        "<p>Chers affamé(e)s du Croisic</p>"
        "<p>Un nouvel article vient d'être publié sur <em>Une faim de vie au Croisic</em> :</p>"
        f"<p><strong>{escape(post.title)}</strong></p>"
        f"<p><a href=\"{escape(url)}\">Lire l'article</a></p>"
        "<p>Stéphane Nédélec</p>"
    )
    recipients = list(
        EmailSubscriber.objects.filter(subscribed=True).values_list("email", flat=True)
    )
    logger.info("Envoi de la notification « %s » à %d abonnés", post.title, len(recipients))
    if not recipients:
        return 0

    sent = 0
    with get_connection() as connection:
        for recipient in recipients:
            email = EmailMultiAlternatives(
                subject, message, settings.DEFAULT_FROM_EMAIL, [recipient], connection=connection
            )
            email.attach_alternative(html_message, "text/html")
            try:
                sent += email.send()
            except Exception as e:
                logger.error("Erreur d'envoi email à un abonné : %s", e)
    logger.info("Notification envoyée à %d/%d abonnés", sent, len(recipients))
    return sent
