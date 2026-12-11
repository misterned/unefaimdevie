import io
import json
import re

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from core.models import Categorie, LectureJour, Post, Rubrique
from core.tests.helpers import cat

NAVIGATEUR = {"HTTP_USER_AGENT": "Mozilla/5.0 (Windows NT 10.0) Chrome/130 Safari/537.36"}


def _post(titre, status=Post.Status.PUBLISHED, **kw):
    auteur, _ = get_user_model().objects.get_or_create(username="auteur")
    kw.setdefault("body", "<p>Le Gogo traverse le port. Il salue les phoques.</p>")
    return Post.objects.create(title=titre, author=auteur, category=cat("Mer"), status=status, **kw)


def _meta(page, propriete):
    trouve = re.search(rf'<meta (?:name|property)="{re.escape(propriete)}" content="([^"]*)"', page)
    return trouve.group(1) if trouve else None


# ------------------------------------------------------------------ adresses

@pytest.mark.django_db
def test_adresse_parlante_et_redirections(client):
    article = _post("Les bêtises du Gogo")
    assert article.get_absolute_url() == f"/post/{article.pk}/les-betises-du-gogo/"

    for ancienne in (f"/post/{article.pk}/", f"/post/{article.pk}/mauvais-titre/",
                     f"/post/{article.pk}/les-betises-du-gogo/%F0%9F%91%87",  # « 👇 » collé
                     f"/post/{article.pk}/les-betises-du-gogo/a/b/"):
        reponse = client.get(ancienne, **NAVIGATEUR)
        assert reponse.status_code == 301
        assert reponse["Location"] == article.get_absolute_url()
    assert LectureJour.objects.count() == 0  # une redirection n'est pas une lecture

    assert client.get(article.get_absolute_url(), **NAVIGATEUR).status_code == 200
    assert sum(LectureJour.objects.values_list("nb", flat=True)) == 1
    assert client.get("/post/99999/", **NAVIGATEUR).status_code == 404


@pytest.mark.django_db
def test_commentaire_et_edition_gardent_leur_adresse(client):
    article = _post("Comment")  # un titre qui ressemble à une route existante
    assert article.get_absolute_url() == f"/post/{article.pk}/comment-article/"
    assert client.get(f"/post/{article.pk}/comment/").status_code == 200  # formulaire


# ------------------------------------------------------------------ balises

@pytest.mark.django_db
def test_balises_d_un_article(client):
    article = _post("Le phoque du port", resume="Un phoque s'invite au port du Croisic.")
    page = client.get(article.get_absolute_url()).content.decode()
    url = f"https://unefaimdevie.fr{article.get_absolute_url()}"

    assert _meta(page, "description") == "Un phoque s&#x27;invite au port du Croisic."
    assert f'<link rel="canonical" href="{url}"' in page
    assert _meta(page, "og:type") == "article" and _meta(page, "og:url") == url
    assert _meta(page, "og:title") == "Le phoque du port"
    assert _meta(page, "og:image") == "https://unefaimdevie.fr/static/core/images/logo.png"
    assert _meta(page, "robots") is None

    jsonld = json.loads(re.search(
        r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
    assert jsonld["@type"] == "BlogPosting" and jsonld["headline"] == "Le phoque du port"
    assert jsonld["mainEntityOfPage"] == url and jsonld["articleSection"] == "Mer"


@pytest.mark.django_db
def test_description_sans_resume_et_brouillon_non_indexe(admin_client):
    article = _post("Sans résumé", body="<p>" + "Le vent souffle sur la jetée. " * 20 + "</p>")
    page = admin_client.get(article.get_absolute_url()).content.decode()
    description = _meta(page, "description")
    assert description.startswith("Le vent souffle") and len(description) <= 161

    brouillon = _post("Brouillon", status=Post.Status.DRAFT)
    page = admin_client.get(brouillon.get_absolute_url()).content.decode()
    assert _meta(page, "robots") == "noindex,nofollow"


@pytest.mark.django_db
def test_balises_des_listes(client):
    accueil = client.get("/").content.decode()
    assert '"@type": "WebSite"' in accueil and _meta(accueil, "og:type") == "website"
    assert 'href="https://unefaimdevie.fr/rss/"' in accueil

    recherche = client.get("/posts/", {"q": "phoque"}).content.decode()
    assert _meta(recherche, "robots") == "noindex,follow"

    rubrique = client.get("/posts/", {"groupe": "mer", "page": "1"}).content.decode()
    assert '<link rel="canonical" href="https://unefaimdevie.fr/posts/?groupe=mer"' in rubrique


@pytest.mark.django_db
def test_presentation_des_rubriques_et_categories(client):
    rubrique = Rubrique.objects.create(nom="Nature", slug="nature",
                                       presentation="La nature au Croisic :\n le Traict.")
    faune = cat("Bestioles")
    faune.rubrique, faune.presentation = rubrique, "Les oiseaux du Croisic."
    faune.save()
    Categorie.objects.create(nom="Plantes", rubrique=rubrique)

    page = client.get("/posts/", {"groupe": "nature"}).content.decode()
    assert '<p class="lo-list-intro">La nature au Croisic : le Traict.</p>' in page
    assert _meta(page, "description") == "La nature au Croisic : le Traict."
    assert re.search(r"<h1[^>]*>\s*Nature\s*</h1>", page)

    page = client.get("/posts/", {"groupe": "nature", "categorie": "bestioles"}).content.decode()
    assert _meta(page, "description") == "Les oiseaux du Croisic."

    # Catégorie sans présentation : rien d'affiché, description par défaut du site.
    page = client.get("/posts/", {"groupe": "nature", "categorie": "Plantes"}).content.decode()
    assert "lo-list-intro" not in page
    assert "webzine" in _meta(page, "description")

    # Recherche : pas de présentation.
    page = client.get("/posts/", {"groupe": "nature", "q": "x"}).content.decode()
    assert "lo-list-intro" not in page


@pytest.mark.django_db
def test_textes_de_presentation_pre_remplis():
    """La migration a rempli les rubriques et catégories existantes du site."""
    from importlib import import_module
    textes = import_module("core.migrations.0010_presentation_textes")
    assert "Croisic" in textes.RUBRIQUES["Mer"]
    assert all("Croisic" in t for t in {**textes.RUBRIQUES, **textes.CATEGORIES}.values())
    assert all(len(t) <= 300 for t in textes.CATEGORIES.values())


# ------------------------------------------------------------------ sitemap, robots, rss

@pytest.mark.django_db
def test_sitemap_robots_et_rss(client):
    article = _post("Le marché")
    _post("Brouillon secret", status=Post.Status.DRAFT)
    rubrique = Rubrique.objects.filter(dans_menu=True).first()

    sitemap = client.get("/sitemap.xml").content.decode()
    assert "<loc>http://testserver/</loc>" in sitemap or "/</loc>" in sitemap
    assert article.get_absolute_url() + "</loc>" in sitemap
    if rubrique:
        assert f"/posts/?groupe={rubrique.slug}</loc>" in sitemap

    robots = client.get("/robots.txt").content.decode()
    assert "Sitemap: https://unefaimdevie.fr/sitemap.xml" in robots and "www." not in robots

    rss = client.get("/rss/")
    contenu = rss.content.decode()
    assert rss.status_code == 200 and "Le marché" in contenu and "Brouillon secret" not in contenu
    assert article.get_absolute_url() in contenu and "Le Gogo traverse le port" in contenu


# ------------------------------------------------------------------ images

@pytest.fixture
def media_tmp(settings, tmp_path):
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path), "base_url": "/media/"},
        },
    }
    return tmp_path


def _png(largeur=3000, hauteur=2000):
    tampon = io.BytesIO()
    Image.new("RGBA", (largeur, hauteur), (0, 128, 128, 120)).save(tampon, format="PNG")
    return SimpleUploadedFile("couverture.png", tampon.getvalue(), content_type="image/png")


@pytest.mark.django_db
def test_image_de_couverture_allegee(media_tmp):
    article = _post("Avec image", image=_png())
    article.refresh_from_db()
    assert article.image.name == "posts/images/opt/couverture.jpg"
    with Image.open(media_tmp / article.image.name) as image:
        assert image.format == "JPEG" and image.size == (1600, 1067)
    assert (media_tmp / "posts/images/couverture.png").exists()  # original conservé

    article.title = "Avec image, retouché"
    article.save()  # pas de nouvelle image : rien ne change
    article.refresh_from_db()
    assert article.image.name == "posts/images/opt/couverture.jpg"


@pytest.mark.django_db
def test_commande_optimiser_images(media_tmp, capsys):
    from django.core.management import call_command

    article = _post("Ancienne")
    (media_tmp / "posts/images").mkdir(parents=True)
    Image.new("RGB", (2400, 1600), "teal").save(media_tmp / "posts/images/vieille.png")
    Post.objects.filter(pk=article.pk).update(image="posts/images/vieille.png")

    call_command("optimiser_images", "--dry-run")
    assert Post.objects.get(pk=article.pk).image.name == "posts/images/vieille.png"

    call_command("optimiser_images")
    assert Post.objects.get(pk=article.pk).image.name == "posts/images/opt/vieille.jpg"
    assert "1 image(s) allégée(s)" in capsys.readouterr().out
    call_command("optimiser_images")  # deuxième passage : rien à faire
    assert "0 image(s)" in capsys.readouterr().out
