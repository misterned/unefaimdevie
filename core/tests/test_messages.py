import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from core.models import Post
from core.tests.helpers import cat

CONFIRMATION = "Commentaire soumis. Il sera publié après validation par un modérateur."


@pytest.mark.django_db
def test_confirmation_affichee_une_seule_fois(client):
    auteur = get_user_model().objects.create_user("auteur", password="x")
    article = Post.objects.create(title="Le port", slug="le-port", author=auteur, body="<p>x</p>",
                                  category=cat("Mer"), status=Post.Status.PUBLISHED)
    url = reverse("post-comment", args=[article.pk])
    client.post(url, {"author_name": "Marie", "content": "Un"})
    client.post(url, {"author_name": "Marie", "content": "Deux"})  # 1er message jamais affiché
    page = client.get(article.get_absolute_url()).content.decode()
    assert page.count(CONFIRMATION) == 1
    assert "lo-message" not in client.get(article.get_absolute_url()).content.decode()


@pytest.mark.django_db
def test_erreur_affichee(client):
    page = client.post(reverse("email-unsubscribe"), {"email": "inconnu@example.com"},
                       follow=True).content.decode()
    assert "lo-message--error" in page and "Adresse non trouvée." in page
