"""Énigmes et réponses fictives : le dépôt est public, les vraies sont dans l'admin."""
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

from core.jeu import distance, lire_point
from core.models import Etape, FaussePiste, Lieu, Parcours, Post
from core.tests.helpers import cat

LAT, LON = 47.2950, -2.5120
UN_METRE = 1 / 111195  # en degrés de latitude


def _post(titre, status=Post.Status.PUBLISHED):
    auteur, _ = get_user_model().objects.get_or_create(username="auteur")
    return Post.objects.create(title=titre, author=auteur, category=cat("Mer"), status=status,
                               body="<p>Texte.</p>")


def _etape(parcours, ordre, **kw):
    lieu = Lieu.objects.create(nom=f"JEU cachette {ordre}", slug=f"cachette-{ordre}",
                               latitude=LAT + (ordre - 1) / 100, longitude=LON)
    valeurs = {"reponse": f"Réponse secrète {ordre}", "enigme": f"Énigme {ordre}",
               "reussite": f"Bravo {ordre}", "indice_1": f"Premier indice {ordre}",
               "indice_2": f"Second indice {ordre}", "prete": True, **kw}
    return Etape.objects.create(parcours=parcours, ordre=ordre, lieu=lieu, **valeurs)


@pytest.fixture
def jeu(db):
    parcours = Parcours.objects.create(titre="Jeu d'essai", slug="essai", publie=True,
                                       conclusion="Tout est trouvé.")
    return parcours, _etape(parcours, 1), _etape(parcours, 2)


def _jouer(client, etape, action="essai", lat=LAT, lon=LON):
    reponse = client.post("/jeu/essai/", {"action": action, "etape": etape.pk,
                                          "lat": lat, "lon": lon})
    assert reponse.status_code == 302 and reponse["Location"] == "/jeu/essai/#jeu"
    return _page(client)


def _page(client):
    return client.get("/jeu/essai/").content.decode()


# ------------------------------------------------------------------ calculs

def test_distance():
    assert distance(LAT, LON, LAT, LON) == 0
    assert distance(0, 0, 1, 0) == pytest.approx(111195, abs=1)
    # À cette latitude, un degré de longitude est plus court qu'un degré de latitude.
    assert distance(47, 0, 47, 1) == pytest.approx(111195 * 0.682, rel=0.001)


@pytest.mark.parametrize("lat,lon", [("", ""), ("abc", "1"), ("nan", "1"), ("inf", "1"),
                                     ("91", "0"), ("0", "181")])
def test_coordonnees_invalides(lat, lon):
    assert lire_point({"lat": lat, "lon": lon}) is None


# ------------------------------------------------------------------ partie

def test_rien_de_la_reponse_avant_la_reussite(client, jeu):
    _, premiere, _ = jeu
    page = _page(client)
    assert "Énigme 1" in page
    page = _jouer(client, premiere, lat=LAT + 0.05)
    for secret in ("secrète", "JEU cachette", "Bravo", "indice 1", "47.295", "Énigme 2"):
        assert secret not in page, secret


def test_reussite_dans_le_rayon_seulement(client, jeu):
    _, premiere, _ = jeu
    page = _jouer(client, premiere, lat=LAT + 61 * UN_METRE)
    assert "Tu brûles" in page and "secrète" not in page
    page = _jouer(client, premiere, lat=LAT + 59 * UN_METRE)
    assert "Réponse secrète 1" in page and "Bravo 1" in page
    assert "+ 90 points" in page and "Énigme 2" in page and "secrète 2" not in page


@pytest.mark.parametrize("metres,mot", [(149, "Tu brûles"), (499, "Tu tiédis"), (900, "Piriac")])
def test_commentaires_de_gogo(client, jeu, metres, mot):
    assert mot in _jouer(client, jeu[1], lat=LAT + metres * UN_METRE)


def test_indices_puis_solution_apres_cinq_essais(client, jeu):
    _, premiere, _ = jeu
    page = _jouer(client, premiere, "indice")
    assert "Premier indice 1" in page and "Second indice 1" not in page
    assert "secrète" not in _jouer(client, premiere, "solution")  # trop tôt
    for _ in range(5):
        page = _jouer(client, premiere, lat=LAT + 0.05)
    assert "Donner sa langue au goéland" in page
    page = _jouer(client, premiere, "solution")
    assert "Réponse secrète 1" in page and "0 point" in page and "Énigme 2" in page


def test_points_avec_plancher(client, jeu):
    _, premiere, _ = jeu
    _jouer(client, premiere, "indice")
    _jouer(client, premiere, "indice")
    _jouer(client, premiere, "indice")  # il n'y en a que deux
    for _ in range(9):
        _jouer(client, premiere, lat=LAT + 0.05)
    assert "+ 20 points" in _jouer(client, premiere)


def test_essai_sans_point_non_compte(client, jeu):
    page = _jouer(client, jeu[1], lat="nan")
    assert "Choisissez d&#x27;abord un point" in page
    assert "+ 100 points" in _jouer(client, jeu[1])


def test_etape_sautee_ou_rejouee_sans_effet(client, jeu):
    _, premiere, seconde = jeu
    assert "Énigme 1" in _jouer(client, seconde, lat=LAT + 0.01)
    _jouer(client, premiere)
    assert "+ 100 points" in _jouer(client, premiere, lat=LAT + 0.05)  # double envoi


def test_fin_et_recommencer(client, jeu):
    _, premiere, seconde = jeu
    _jouer(client, premiere)
    page = _jouer(client, seconde, lat=LAT + 0.01)
    assert "Tout est trouvé." in page and "200 points" in page
    page = _jouer(client, premiere, "recommencer")
    assert "Énigme 1" in page and "secrète" not in page


def _piste(etape, slug, metres, message, rayon=60):
    lieu = Lieu.objects.create(nom=f"JEU piège {slug}", slug=slug,
                               latitude=round(LAT + metres * UN_METRE, 6), longitude=LON)
    return FaussePiste.objects.create(etape=etape, lieu=lieu, rayon=rayon, message=message)


def test_fausse_piste(client, jeu):
    _, premiere, seconde = jeu
    _piste(premiere, "a", 300, "Raté, mais de peu.")
    _piste(seconde, "b", 600, "Piège d'une autre étape.")
    page = _page(client)
    assert "Raté, mais" not in page
    page = _jouer(client, premiere, lat=LAT + 330 * UN_METRE)
    assert "Raté, mais de peu." in page and "Tu tiédis" not in page
    assert "JEU piège" not in page and "secrète" not in page
    assert "Piriac" in _jouer(client, premiere, lat=LAT + 600 * UN_METRE)
    assert "+ 80 points" in _jouer(client, premiere)  # deux essais ratés


def test_fausse_piste_la_plus_proche_et_bonne_reponse_prioritaire(client, jeu):
    _, premiere, _ = jeu
    _piste(premiere, "large", 300, "Piège large.", rayon=1000)
    _piste(premiere, "precis", 400, "Piège précis.")
    assert "Piège précis." in _jouer(client, premiere, lat=LAT + 390 * UN_METRE)
    assert "Piège large." in _jouer(client, premiere, lat=LAT + 200 * UN_METRE)
    assert "Réponse secrète 1" in _jouer(client, premiere)


# ------------------------------------------------------------------ ouverture

@pytest.mark.parametrize("cas", ["pas prête", "article en brouillon", "date à venir"])
def test_etape_fermee(client, jeu, cas):
    _, premiere, _ = jeu
    if cas == "pas prête":
        premiere.prete = False
    elif cas == "article en brouillon":
        premiere.article = _post("Titre secret", Post.Status.DRAFT)
    else:
        premiere.ouverte_le = timezone.now() + timedelta(days=1)
    premiere.save()
    assert "pas encore ouverte" in _page(client)
    page = _jouer(client, premiere)  # même avec le bon point
    assert "pas encore ouverte" in page and "Énigme 1" not in page
    assert "secret" not in page.lower()


def test_article_propose_apres_la_reussite(client, jeu):
    _, premiere, _ = jeu
    premiere.article = _post("Épisode un")
    premiere.save()
    assert "Épisode un" not in _page(client)
    assert premiere.article.get_absolute_url() in _jouer(client, premiere)


def test_ton_grave_sans_points_ni_plaisanterie(client, jeu):
    _, premiere, _ = jeu
    premiere.ton_grave = True
    premiere.save()
    page = _jouer(client, premiere, lat=LAT + 100 * UN_METRE)
    assert "Vous êtes tout près." in page and "Gogo" not in page.split('id="jeu"')[1]
    page = _jouer(client, premiere)
    assert "+ " not in page and "· 0 point" in page


# ------------------------------------------------------------------ publication

def test_jeu_non_publie_reserve_aux_animateurs(client, admin_client, jeu):
    parcours, premiere, _ = jeu
    Parcours.objects.update(publie=False)
    Etape.objects.update(prete=False)
    assert client.get("/jeu/essai/").status_code == 404
    assert client.post("/jeu/essai/", {"action": "recommencer"}).status_code == 404
    assert "/jeu/essai/" not in client.get("/sitemap.xml").content.decode()
    page = _page(admin_client)
    assert "Aperçu animateur" in page and "Énigme 1" in page and "noindex" in page


def test_annonce_sur_la_carte_et_plan_du_site(client, jeu):
    assert 'href="/jeu/essai/"' in client.get("/carte/").content.decode()
    assert "/jeu/essai/" in client.get("/sitemap.xml").content.decode()


def test_visiter_sans_jouer_ne_cree_pas_de_session(client, jeu):
    _page(client)
    assert "sessionid" not in client.cookies


def test_controles_de_saisie(jeu):
    _, premiere, _ = jeu
    premiere.lieu.latitude = None
    premiere.image = "jeu/a.jpg"
    with pytest.raises(ValidationError) as erreur:
        premiere.full_clean()
    assert set(erreur.value.message_dict) == {"lieu", "image_credit"}


def test_admin_parcours(admin_client, jeu):
    page = admin_client.get(f"/admin/core/parcours/{jeu[0].pk}/change/").content.decode()
    assert "Version corsée" in page
