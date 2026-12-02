import pytest
from django.core.management import call_command
from django.core.management.base import CommandError


@pytest.mark.django_db
def test_le_site_refuse_d_etre_affiche_dans_un_cadre(client):
    assert client.get("/").headers["X-Frame-Options"] == "DENY"


@pytest.mark.django_db
def test_seed_refuse_le_mot_de_passe_par_defaut_en_production(monkeypatch):
    monkeypatch.setenv("WEBSITE_SITE_NAME", "unefaimdevie")
    with pytest.raises(CommandError):
        call_command("seed_demo_data")


def test_reglages_https_par_defaut_hors_debug(monkeypatch):
    import importlib

    import croisicwebzine.settings as reglages

    for nom in ("DEBUG", "SECURE_SSL_REDIRECT", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE",
                "SECURE_HSTS_SECONDS"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv("WEBSITE_SITE_NAME", "unefaimdevie")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x" * 50)
    # La production exige le stockage Azure des médias : valeurs factices pour le test.
    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_NAME", "compte")
    monkeypatch.setenv("AZURE_STORAGE_CONTAINER", "media")
    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_KEY", "Y2xl")
    try:
        prod = importlib.reload(reglages)
        assert prod.DEBUG is False
        assert prod.SECURE_SSL_REDIRECT and prod.SESSION_COOKIE_SECURE and prod.CSRF_COOKIE_SECURE
        assert prod.SECURE_HSTS_SECONDS == 31536000

        monkeypatch.delenv("DJANGO_SECRET_KEY")
        with pytest.raises(Exception, match="DJANGO_SECRET_KEY"):
            importlib.reload(reglages)
    finally:
        monkeypatch.undo()
        importlib.reload(reglages)


@pytest.mark.django_db
def test_brouillon_invisible_pour_le_public(client, admin_client):
    from django.contrib.auth import get_user_model

    from core.models import Post
    from core.tests.helpers import cat

    auteur = get_user_model().objects.create_user("auteur", password="x")
    brouillon = Post.objects.create(title="Secret", slug="secret", author=auteur, body="<p>x</p>",
                                    category=cat("Mer"), status=Post.Status.DRAFT)
    assert client.get(brouillon.get_absolute_url()).status_code == 404
    client.force_login(auteur)  # simple compte, ni animateur ni admin
    assert client.get(brouillon.get_absolute_url()).status_code == 404
    assert admin_client.get(brouillon.get_absolute_url()).status_code == 200
