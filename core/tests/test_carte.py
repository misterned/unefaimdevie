import json
import re

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from core.models import Lieu, Post
from core.tests.helpers import cat


def _post(titre, status=Post.Status.PUBLISHED):
    auteur, _ = get_user_model().objects.get_or_create(username="auteur")
    return Post.objects.create(title=titre, author=auteur, category=cat("Mer"), status=status,
                               body="<p>Texte.</p>")


def _lieu(nom, *articles, **kw):
    valeurs = {"latitude": "47.295000", "longitude": "-2.512000", "publie": True, **kw}
    lieu = Lieu.objects.create(nom=nom, slug=nom.lower().replace(" ", "-"), **valeurs)
    lieu.articles.set(articles)
    return lieu


def _json(page):
    return json.loads(re.search(r'<script id="lieux-carte"[^>]*>(.*?)</script>', page, re.S)[1])


@pytest.mark.django_db
def test_carte_montre_les_lieux_visibles_et_leurs_articles(client):
    article = _post("La vieille criée")
    _lieu("Ancienne criée", article, epoque="1878")
    page = client.get("/carte/").content.decode()
    (lieu,) = _json(page)
    assert (lieu["nom"], lieu["lat"], lieu["lon"]) == ("Ancienne criée", 47.295, -2.512)
    assert lieu["articles"] == [{"titre": "La vieille criée", "url": article.get_absolute_url()}]
    assert f'href="{article.get_absolute_url()}"' in page  # lisible aussi sans JavaScript


@pytest.mark.django_db
def test_rien_de_masque_ni_de_brouillon_dans_le_code_source(client):
    publie = _post("Article en ligne")
    brouillon = _post("Article secret", status=Post.Status.DRAFT)
    _lieu("Port visible", publie, brouillon)
    _lieu("Cachette", publie, publie=False)
    for adresse in ("/carte/", publie.get_absolute_url()):
        page = client.get(adresse).content.decode()
        assert "Port visible" in page
        assert "Article secret" not in page and "article-secret" not in page
        assert "Cachette" not in page


@pytest.mark.django_db
def test_mini_carte_seulement_sur_les_articles_relies(client):
    relie, seul = _post("Relié"), _post("Seul")
    _lieu("Jetée", relie)
    assert "data-carte" in client.get(relie.get_absolute_url()).content.decode()
    page = client.get(seul.get_absolute_url()).content.decode()
    assert "data-carte" not in page and "carte.js" not in page


@pytest.mark.django_db
def test_sans_coordonnees_un_lieu_ne_peut_pas_etre_visible():
    lieu = Lieu(nom="Quelque part", slug="quelque-part", publie=True, latitude="47.29")
    with pytest.raises(ValidationError, match="Placez le lieu sur la carte"):
        lieu.full_clean()
    with pytest.raises(IntegrityError), transaction.atomic():
        lieu.save()
    lieu.publie = False
    lieu.full_clean()
    lieu.save()


@pytest.mark.django_db
def test_texte_saisi_echappe(client):
    _lieu("Criée", description="</script><script>alert(1)</script>")
    page = client.get("/carte/").content.decode()
    assert "<script>alert(1)" not in page
    assert _json(page)[0]["description"] == "</script><script>alert(1)</script>"


@pytest.mark.django_db
def test_acces_et_precision_signales(client):
    _lieu("Villa", acces=Lieu.Acces.PRIVE, precision=Lieu.Precision.RUE)
    page = client.get("/carte/").content.decode()
    assert "Emplacement à la rue près. Propriété privée" in page


@pytest.mark.django_db
def test_lien_du_menu_et_plan_du_site_des_le_premier_lieu(client):
    page = client.get("/carte/")
    assert page.status_code == 200 and "noindex" in page.content.decode()
    assert 'href="/carte/"' not in client.get("/").content.decode()
    assert "/carte/" not in client.get("/sitemap.xml").content.decode()
    _lieu("Port")
    assert 'href="/carte/"' in client.get("/").content.decode()
    assert "/carte/" in client.get("/sitemap.xml").content.decode()


@pytest.mark.django_db
def test_admin_formulaire_avec_carte(admin_client):
    page = admin_client.get("/admin/core/lieu/add/").content.decode()
    assert "carte-admin.js" in page
    donnees = {"nom": "Port", "slug": "port", "precision": "exacte", "acces": "public",
               "publie": "on"}
    reponse = admin_client.post("/admin/core/lieu/add/", donnees)
    assert "Placez le lieu sur la carte" in reponse.content.decode()
    reponse = admin_client.post("/admin/core/lieu/add/",
                                {**donnees, "latitude": "47.295", "longitude": "-2.512"})
    assert reponse.status_code == 302 and Lieu.objects.get().publie


@pytest.mark.django_db
def test_liste_repliee_et_cadrage_commune_sur_la_grande_carte_seulement(client):
    article = _post("Le port")
    _lieu("Port", article)
    grande = client.get("/carte/").content.decode()
    assert "Voir la liste des lieux (1)" in grande and "data-commune" in grande
    mini = client.get(article.get_absolute_url()).content.decode()
    assert "<details" not in mini and "data-commune" not in mini
