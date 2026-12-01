import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from core.models import Categorie, Post, Rubrique


@pytest.mark.django_db
def test_migration_creates_default_rubriques_and_categories():
    assert list(Rubrique.objects.values_list("slug", flat=True)) == ["vie-locale", "culture", "mer"]
    assert Categorie.objects.get(nom="Faune").rubrique.slug == "vie-locale"


@pytest.mark.django_db
def test_new_category_from_admin_appears_without_code_change():
    vie_locale = Rubrique.objects.get(slug="vie-locale")
    marche = Categorie.objects.create(nom="Marché", rubrique=vie_locale, ordre=99)
    user = get_user_model().objects.create(username="auteur")
    Post.objects.create(
        title="Le marché du mercredi", author=user, body="B",
        category=marche, status=Post.Status.PUBLISHED,
    )

    response = Client().get(reverse("post-list"), {"groupe": "vie-locale"})
    assert "categorie=March%C3%A9" in response.content.decode()
    assert "Le marché du mercredi" in response.content.decode()

    response = Client().get(reverse("post-list"), {"groupe": "vie-locale", "categorie": "marché"})
    assert "Le marché du mercredi" in response.content.decode()


@pytest.mark.django_db
def test_menu_lists_rubriques_from_database():
    Rubrique.objects.create(nom="Gastronomie", slug="gastronomie", ordre=4)
    Rubrique.objects.filter(slug="mer").update(dans_menu=False)

    html = Client().get(reverse("home")).content.decode()
    assert "?groupe=gastronomie" in html
    assert "?groupe=mer" not in html


@pytest.mark.django_db
def test_admin_pages_for_categories(admin_client):
    for url in ("/admin/core/rubrique/", "/admin/core/categorie/", "/admin/core/post/add/"):
        assert admin_client.get(url).status_code == 200
