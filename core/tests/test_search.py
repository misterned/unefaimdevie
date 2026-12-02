import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from core.models import Categorie, Post, Rubrique
from core.search import articles_lies, normaliser, rechercher
from core.tests.helpers import cat


def _post(titre, body="<p>Texte.</p>", categorie="Divers", status=Post.Status.PUBLISHED, **kw):
    auteur, _ = get_user_model().objects.get_or_create(username="auteur")
    slug = normaliser(titre).replace(" ", "-").replace("'", "")
    categorie = categorie if isinstance(categorie, Categorie) else cat(categorie)
    return Post.objects.create(title=titre, slug=slug, author=auteur, body=body,
                               category=categorie, status=status, **kw)


def _titres(qs):
    return [p.title for p in qs]


def test_normaliser_ignore_accents_majuscules_et_html():
    assert normaliser("<p>L&rsquo;Éolienne &amp; le Côté</p>") == "l'eolienne & le cote"


@pytest.mark.django_db
def test_recherche_sans_accents_et_dans_le_texte():
    _post("Pendant ce temps, sous l'éolienne")
    _post("Le marché", body="<p>Une <strong>Éolienne</strong> au loin.</p>")
    _post("La plage")
    resultat = rechercher(Post.objects.all(), "EOLIENNE")
    assert _titres(resultat) == ["Pendant ce temps, sous l'éolienne", "Le marché"]


@pytest.mark.django_db
def test_recherche_tous_les_mots_et_pertinence():
    _post("Gogo à la plage", body="<p>Le port.</p>")
    _post("Le port", body="<p>Gogo y passe.</p>")
    _post("Gogo seul")
    resultat = rechercher(Post.objects.all(), "gogo port")
    assert set(_titres(resultat)) == {"Gogo à la plage", "Le port"}
    assert rechercher(Post.objects.all(), "x").count() == 0  # mot trop court
    assert rechercher(Post.objects.all(), "introuvable").count() == 0


@pytest.mark.django_db
def test_recherche_dans_la_categorie_et_le_resume():
    _post("Un titre", categorie="Faune")
    _post("Autre titre", resume="On y croise des phoques.")
    assert _titres(rechercher(Post.objects.all(), "faune")) == ["Un titre"]
    assert _titres(rechercher(Post.objects.all(), "phoque")) == ["Autre titre"]


@pytest.mark.django_db
def test_page_de_recherche(client):
    _post("Sous l'éolienne")
    _post("Brouillon éolienne", status=Post.Status.DRAFT)
    page = client.get(reverse("post-list"), {"q": "eolienne"})
    contenu = page.content.decode()
    assert page.status_code == 200
    assert "Sous l&#x27;éolienne" in contenu and "Brouillon" not in contenu
    assert "1 résultat pour « eolienne »" in contenu

    vide = client.get(reverse("post-list"), {"q": "zzzz"}).content.decode()
    assert "Aucun article ne contient" in vide and "Aucun résultat pour" in vide


@pytest.mark.django_db
def test_pagination_garde_la_recherche(client):
    for i in range(12):
        _post(f"Marché numéro {i}")
    contenu = client.get(reverse("post-list"), {"q": "marche"}).content.decode()
    assert "12 résultats" in contenu
    assert "?q=marche&amp;page=2" in contenu


@pytest.mark.django_db
def test_articles_lies_meme_categorie_puis_rubrique_puis_recents(client):
    mer = Rubrique.objects.create(nom="Rubrique test", slug="rubrique-test")
    faune = Categorie.objects.create(nom="Animaux test", rubrique=mer)
    peche = Categorie.objects.create(nom="Pêche test", rubrique=mer)
    article = _post("Le phoque", categorie=faune)
    meme_cat = _post("La mouette", categorie=faune)
    _post("Brouillon", categorie=faune, status=Post.Status.DRAFT)
    meme_rubrique = _post("La sardine", categorie=peche)
    recent = _post("Le marché", categorie="Divers")

    assert articles_lies(article) == [meme_cat, meme_rubrique, recent]

    page = client.get(article.get_absolute_url()).content.decode()
    assert "À lire aussi" in page and "La mouette" in page and "Brouillon" not in page


@pytest.mark.django_db
def test_pas_de_section_si_seul_article(client):
    article = _post("Unique")
    assert articles_lies(article) == []
    assert "À lire aussi" not in client.get(article.get_absolute_url()).content.decode()
