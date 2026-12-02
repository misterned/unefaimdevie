import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse

from core.models import Comment, Post
from core.models_email import EmailSubscriber
from core.tests.helpers import cat

ADMIN = "admin@example.com"


@pytest.fixture
def boite(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.NOTIFICATION_ADMIN_EMAIL = ADMIN


@pytest.fixture
def article():
    auteur = get_user_model().objects.create_user("auteur", password="x")
    return Post.objects.create(title="Le port", slug="le-port", author=auteur, body="<p>x</p>",
                               category=cat("Mer"), status=Post.Status.PUBLISHED)


@pytest.mark.django_db
def test_alerte_a_chaque_commentaire(client, boite, article):
    client.post(reverse("post-comment", args=[article.pk]), {
        "author_name": "Marie", "author_email": "marie@example.com", "content": "Bravo !",
    })
    assert Comment.objects.get().status == Comment.Status.PENDING
    assert len(mail.outbox) == 1
    alerte = mail.outbox[0]
    assert alerte.to == [ADMIN] and alerte.reply_to == ["marie@example.com"]
    assert alerte.subject == "[Une faim de vie] Commentaire à valider : Le port"
    assert "Marie <marie@example.com>" in alerte.body and "Bravo !" in alerte.body
    assert "https://unefaimdevie.fr/moderation/comments/" in alerte.body


@pytest.mark.django_db
def test_commentaire_enregistre_meme_si_l_alerte_echoue(client, boite, article, settings):
    settings.EMAIL_BACKEND = "core.tests.test_alertes.BackendEnPanne"
    reponse = client.post(reverse("post-comment", args=[article.pk]),
                          {"author_name": "Jean", "content": "Merci"})
    assert reponse.status_code == 302 and Comment.objects.count() == 1


@pytest.mark.django_db
def test_alerte_a_chaque_nouvel_abonne_seulement(client, boite):
    url = reverse("email-subscribe")
    client.post(url, {"email": "a@example.com"})
    assert len(mail.outbox) == 1
    sujet = "[Une faim de vie] Nouvel abonné à la newsletter : a@example.com"
    assert mail.outbox[0].subject == sujet
    assert "Nombre d'abonnés : 1" in mail.outbox[0].body

    client.post(url, {"email": "a@example.com"})  # déjà abonné : pas de nouvelle alerte
    assert len(mail.outbox) == 1

    EmailSubscriber.objects.filter(email="a@example.com").update(subscribed=False)
    client.post(url, {"email": "a@example.com"})  # réabonnement : alerte
    assert len(mail.outbox) == 2


@pytest.mark.django_db
def test_pas_d_alerte_si_adresse_vide(client, boite, settings):
    settings.NOTIFICATION_ADMIN_EMAIL = ""
    client.post(reverse("email-subscribe"), {"email": "b@example.com"})
    assert not mail.outbox and EmailSubscriber.objects.filter(email="b@example.com").exists()


class BackendEnPanne:
    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, messages):
        raise ConnectionError("SMTP indisponible")
