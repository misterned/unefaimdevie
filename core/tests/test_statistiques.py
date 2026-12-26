"""Statistiques de l'admin (jeu, page Carte), avis de réponse et rappel de la Carte."""
import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client
from django.urls import reverse

from core.avis import aviser_reponse, email_du_jeton, lien_arret
from core.models import (
    ClicCarteJour,
    Comment,
    Etape,
    FaussePiste,
    Lieu,
    Parcours,
    PartieFinie,
    Post,
    RefusAvis,
    StatEtape,
    VisiteCarteJour,
)
from core.newsletter import construire_newsletter
from core.tests.helpers import cat

pytestmark = pytest.mark.django_db
NAVIGATEUR = {"HTTP_USER_AGENT": "Mozilla/5.0 (Macintosh) Safari/605.1.15"}
LAT, LON = 47.2950, -2.5120
UN_METRE = 1 / 111195


@pytest.fixture
def visiteur():
    return Client(**NAVIGATEUR)


@pytest.fixture
def boite(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.SITE_URL = "https://unefaimdevie.fr"


def _post(titre="Le port"):
    auteur, _ = get_user_model().objects.get_or_create(username="auteur")
    return Post.objects.create(title=titre, author=auteur, category=cat("Mer"),
                               status=Post.Status.PUBLISHED, body="<p>Texte.</p>")


@pytest.fixture
def jeu():
    parcours = Parcours.objects.create(titre="Jeu d'essai", slug="essai", publie=True)
    etapes = []
    for ordre in (1, 2):
        lieu = Lieu.objects.create(nom=f"JEU {ordre}", slug=f"jeu-{ordre}",
                                   latitude=LAT + (ordre - 1) / 100, longitude=LON)
        etapes.append(Etape.objects.create(
            parcours=parcours, ordre=ordre, lieu=lieu, reponse=f"Réponse {ordre}",
            enigme=f"Énigme {ordre}", reussite="Bravo", indice_1="Indice", prete=True))
    piege = Lieu.objects.create(nom="JEU piège", slug="piege", latitude=LAT + 0.005,
                                longitude=LON)
    FaussePiste.objects.create(etape=etapes[0], lieu=piege, rayon=60, message="Raté, malin.")
    return parcours, etapes


def _coup(client, etape, action="essai", lat=LAT, lon=LON):
    client.post("/jeu/essai/", {"action": action, "etape": etape.pk, "lat": lat, "lon": lon})


# ------------------------------------------------------------------ jeu

def test_statistiques_du_jeu(visiteur, jeu):
    parcours, (e1, e2) = jeu
    _coup(visiteur, e1, "indice")
    _coup(visiteur, e1, lat=LAT + 0.005)        # dans le piège
    _coup(visiteur, e1, lat=LAT + 0.05)         # loin
    _coup(visiteur, e1)                         # trouvée
    s1 = StatEtape.objects.get(etape=e1)
    assert (s1.joueurs, s1.essais, s1.fausses_pistes, s1.trouvees, s1.indices) == (1, 3, 1, 1, 1)
    assert not PartieFinie.objects.exists()
    for _ in range(5):
        _coup(visiteur, e2, lat=LAT + 0.5)
    _coup(visiteur, e2, "solution")
    s2 = StatEtape.objects.get(etape=e2)
    assert (s2.joueurs, s2.essais, s2.solutions) == (1, 5, 1)
    # 100 - 2 essais ratés - 1 indice = 65 pour l'étape 1, 0 pour la solution.
    assert list(PartieFinie.objects.values_list("score", flat=True)) == [65]


def test_animateurs_et_robots_ne_comptent_pas(jeu):
    _, (e1, _) = jeu
    admin = get_user_model().objects.create_superuser("chef", password="x")
    animateur = Client(**NAVIGATEUR)
    animateur.force_login(admin)
    _coup(animateur, e1)
    _coup(Client(HTTP_USER_AGENT="Googlebot/2.1"), e1)
    assert not StatEtape.objects.exists()


def test_tableau_dans_l_admin(visiteur, jeu, admin_client):
    parcours, (e1, _) = jeu
    _coup(visiteur, e1)
    page = admin_client.get(f"/admin/core/parcours/{parcours.pk}/change/").content.decode()
    assert "Statistiques des joueurs" in page and "Clics par joueur" in page


# ------------------------------------------------------------------ page Carte

def test_un_visiteur_par_jour_sur_la_carte(visiteur, admin_client):
    visiteur.get("/carte/")
    visiteur.get("/carte/")
    Client(**NAVIGATEUR).get("/carte/")
    admin_client.get("/carte/")
    assert VisiteCarteJour.objects.get().visites == 2


def test_clics_sur_la_carte(visiteur, jeu, admin_client):
    article = _post()
    url = reverse("carte-clic")
    visiteur.post(url, {"cible": article.get_absolute_url(), "origine": "carte"})
    visiteur.post(url, {"cible": article.get_absolute_url() + "#x", "origine": "carte"})
    visiteur.post(url, {"cible": "/jeu/essai/", "origine": "annonce"})
    for faux in ("https://ailleurs.fr/", "//ailleurs.fr/x", "/admin/", "/n-existe-pas/", ""):
        assert visiteur.post(url, {"cible": faux, "origine": "liste"}).status_code == 204
    assert ClicCarteJour.objects.filter(origine="carte").get().nb == 2
    assert ClicCarteJour.objects.count() == 2
    page = admin_client.get("/admin/core/visitecartejour/").content.decode()
    assert "Le port" in page and "Jeu : Jeu d&#x27;essai" in page


# ------------------------------------------------------------------ avis de réponse

def _commentaire(article, nom, email="", parent=None, status=Comment.Status.APPROVED):
    return Comment.objects.create(post=article, author_name=nom, author_email=email,
                                  content=f"Texte de {nom}", parent=parent, status=status)


def test_reponse_validee_previent_le_fil(boite, django_capture_on_commit_callbacks):
    article = _post()
    depart = _commentaire(article, "Anne", "anne@exemple.fr")
    with django_capture_on_commit_callbacks(execute=True):
        reponse = _commentaire(article, "Bruno", "bruno@exemple.fr", parent=depart)
        attente = _commentaire(article, "Chloé", "CHLOE@exemple.fr", parent=reponse,
                               status=Comment.Status.PENDING)
    assert len(mail.outbox) == 1  # la réponse de Bruno à Anne (créée validée)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        attente.status = Comment.Status.APPROVED
        attente.save()
    assert sorted(m.to[0] for m in mail.outbox) == ["anne@exemple.fr", "bruno@exemple.fr"]
    message = mail.outbox[0]
    assert "Chloé" in message.subject and f"#commentaire-{attente.pk}" in message.body
    assert "List-Unsubscribe" in message.extra_headers
    # Une seule fois, même si la réponse est de nouveau enregistrée.
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        attente.save()
    assert aviser_reponse(attente.pk) == 0 and mail.outbox == []


def test_pas_d_avis_a_soi_meme_ni_apres_refus(boite, django_capture_on_commit_callbacks):
    article = _post()
    depart = _commentaire(article, "Anne", "anne@exemple.fr")
    with django_capture_on_commit_callbacks(execute=True):
        _commentaire(article, "Anne encore", "Anne@Exemple.fr", parent=depart)
    assert mail.outbox == []
    RefusAvis.objects.create(email="anne@exemple.fr")
    with django_capture_on_commit_callbacks(execute=True):
        _commentaire(article, "Bruno", "bruno@exemple.fr", parent=depart)
    assert mail.outbox == []


def test_lien_d_arret_des_avis(client, boite):
    lien = lien_arret("Anne@Exemple.fr")
    chemin = lien.replace("https://unefaimdevie.fr", "")
    assert email_du_jeton(chemin.rstrip("/").rsplit("/", 1)[1]) == "anne@exemple.fr"
    assert "Arrêter les avis" in client.get(chemin).content.decode()
    assert not RefusAvis.objects.exists()  # un simple affichage ne suffit pas
    assert "est fait" in client.post(chemin).content.decode()
    assert RefusAvis.objects.filter(email="anne@exemple.fr").exists()
    assert client.get("/commentaires/avis/faux/").status_code == 400


# ------------------------------------------------------------------ newsletter

def test_la_newsletter_rappelle_la_carte(settings):
    settings.SITE_URL = "https://unefaimdevie.fr"
    article = {"titre": "Le port", "url": "https://unefaimdevie.fr/post/1/", "image_url": "",
               "categorie": "", "body": "<p>x</p>", "resume": "Résumé."}
    _, texte, html = construire_newsletter([article])
    assert "LA CARTE DU CROISIC" in texte and "https://unefaimdevie.fr/carte/" in html
    assert "caché un jeu" not in texte
    Parcours.objects.create(titre="Cinq portes", slug="cinq", publie=True)
    _, texte, html = construire_newsletter([article])
    assert "« Cinq portes »" in texte and "https://unefaimdevie.fr/jeu/cinq/" in html


# ------------------------------------------------------------------ accueil

def test_derniers_commentaires_en_accueil(client):
    article = _post()
    brouillon = Post.objects.create(title="Brouillon", author=article.author,
                                    category=cat("Mer"), body="<p>x</p>")
    _commentaire(article, "Anne", "anne@exemple.fr")
    _commentaire(article, "Bruno", status=Comment.Status.PENDING)
    _commentaire(brouillon, "Chloé")
    page = client.get("/").content.decode()
    assert "Les derniers commentaires" in page and "Texte de Anne" in page
    assert "Bruno" not in page and "Chloé" not in page and "anne@exemple.fr" not in page


def test_clic_compte_a_l_arrivee_grace_au_cookie(visiteur, jeu):
    article = _post()
    visiteur.cookies["carte_clic"] = "carte"
    # La redirection vers l'adresse complète garde le cookie : on compte la page finale.
    assert visiteur.get(f"/post/{article.pk}/").status_code == 301
    assert not ClicCarteJour.objects.exists()
    reponse = visiteur.get(article.get_absolute_url())
    assert ClicCarteJour.objects.get().cible == article.get_absolute_url()
    assert reponse.cookies["carte_clic"]["max-age"] == 0
    visiteur.get(article.get_absolute_url())  # cookie effacé : pas de second compte
    assert ClicCarteJour.objects.get().nb == 1
    visiteur.cookies["carte_clic"] = "nimportequoi"
    visiteur.get("/jeu/essai/")
    assert ClicCarteJour.objects.get(cible="/jeu/essai/").origine == "autre"
