from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from core.lectures import articles_preferes, importer_csv, statistiques
from core.models import LectureJour, Post
from core.tests.helpers import cat

NAVIGATEUR = {"HTTP_USER_AGENT": "Mozilla/5.0 (Windows NT 10.0) Chrome/130 Safari/537.36"}


def _post(titre, status=Post.Status.PUBLISHED):
    auteur, _ = get_user_model().objects.get_or_create(username="auteur")
    return Post.objects.create(title=titre, slug=titre.lower().replace(" ", "-"), author=auteur,
                               body="<p>x</p>", category=cat("Mer"), status=status)


def _lectures(post):
    return sum(LectureJour.objects.filter(post=post).values_list("nb", flat=True))


# ------------------------------------------------------------------ comptage

@pytest.mark.django_db
def test_une_lecture_par_visiteur_et_par_jour(client):
    article = _post("Le port")
    client.get(article.get_absolute_url(), **NAVIGATEUR)
    client.get(article.get_absolute_url(), **NAVIGATEUR)  # même navigateur (cookie)
    assert _lectures(article) == 1

    autre_visiteur = client.__class__()
    autre_visiteur.get(article.get_absolute_url(), **NAVIGATEUR)
    assert _lectures(article) == 2
    assert LectureJour.objects.get().jour == timezone.localdate()


@pytest.mark.django_db
def test_cookie_garde_plusieurs_articles(client):
    a, b = _post("Le port"), _post("La plage")
    for article in (a, b, a, b):
        client.get(article.get_absolute_url(), **NAVIGATEUR)
    assert (_lectures(a), _lectures(b)) == (1, 1)


@pytest.mark.django_db
def test_base_occupee_n_empeche_pas_d_afficher_l_article(client, monkeypatch):
    from django.db import OperationalError

    def base_verrouillee(*args, **kwargs):
        raise OperationalError("database is locked")

    monkeypatch.setattr("core.lectures.incrementer", base_verrouillee)
    article = _post("Le port")
    reponse = client.get(article.get_absolute_url(), **NAVIGATEUR)
    assert reponse.status_code == 200
    assert "lus" not in reponse.cookies  # pas comptée : sera retentée à la prochaine visite


@pytest.mark.django_db
@pytest.mark.parametrize("agent", ["Googlebot/2.1", "facebookexternalhit/1.1", "curl/8.0", ""])
def test_robots_non_comptes(client, agent):
    article = _post("Le port")
    client.get(article.get_absolute_url(), HTTP_USER_AGENT=agent)
    assert _lectures(article) == 0


@pytest.mark.django_db
def test_prechargement_et_admin_non_comptes(client, admin_client):
    article = _post("Le port")
    client.get(article.get_absolute_url(), HTTP_SEC_PURPOSE="prefetch", **NAVIGATEUR)
    admin_client.get(article.get_absolute_url(), **NAVIGATEUR)
    assert _lectures(article) == 0


@pytest.mark.django_db
def test_brouillon_non_compte(client):
    brouillon = _post("Brouillon", status=Post.Status.DRAFT)
    client.get(brouillon.get_absolute_url(), **NAVIGATEUR)
    assert _lectures(brouillon) == 0


# ------------------------------------------------------------------ classement

@pytest.mark.django_db
def test_classement_sur_30_jours_publies_seulement():
    aujourdhui = timezone.localdate()
    a, b, c = _post("A"), _post("B"), _post("C")
    brouillon = _post("Brouillon", status=Post.Status.DRAFT)
    LectureJour.objects.create(post=a, jour=aujourdhui, nb=5)
    LectureJour.objects.create(post=a, jour=aujourdhui - timedelta(days=29), nb=5)
    LectureJour.objects.create(post=b, jour=aujourdhui, nb=7)
    LectureJour.objects.create(post=c, jour=aujourdhui - timedelta(days=30), nb=100)  # trop vieux
    LectureJour.objects.create(post=brouillon, jour=aujourdhui, nb=50)

    preferes = articles_preferes()
    assert preferes == [a, b]
    assert preferes[0].total_lectures == 10


@pytest.mark.django_db
def test_section_accueil(client):
    assert "Les préférés des affamés" not in client.get("/").content.decode()

    article = _post("Le phoque du port")
    LectureJour.objects.create(post=article, jour=timezone.localdate(), nb=3)
    page = client.get("/").content.decode()
    assert "Les préférés des affamés" in page and "Le phoque du port" in page
    assert page.index("Les préférés des affamés") < page.index("lettre des affamés")


# ------------------------------------------------------------------ statistiques

@pytest.mark.django_db
def test_statistiques_totaux_tri_et_semaines():
    aujourdhui = timezone.localdate()
    a, b = _post("Alpha"), _post("Beta")
    brouillon = _post("Brouillon", status=Post.Status.DRAFT)
    LectureJour.objects.create(post=a, jour=aujourdhui, nb=2)
    LectureJour.objects.create(post=a, jour=aujourdhui - timedelta(days=40), nb=10)
    LectureJour.objects.create(post=b, jour=aujourdhui - timedelta(days=3), nb=5)
    LectureJour.objects.create(post=brouillon, jour=aujourdhui, nb=99)

    stats = statistiques()
    assert stats["articles"] == [b, a]  # tri par défaut : 30 jours
    lu = stats["articles"][1]
    assert (lu.l7, lu.l30, lu.l90, lu.total) == (2, 2, 12, 12)
    assert stats["totaux"] == {"l7": 7, "l30": 7, "l90": 17, "total": 17}
    assert len(stats["courbe"]) == 26 and stats["courbe"][-1]["debut"].weekday() == 0
    assert sum(s["nb"] for s in stats["courbe"]) == 17

    assert statistiques(tri="-total")["articles"] == [a, b]
    assert statistiques(tri="titre")["articles"] == [a, b]
    assert statistiques(tri="n'importe quoi")["tri"] == "-l30"


@pytest.mark.django_db
def test_statistiques_demarrage_des_articles():
    article = _post("Nouveau")
    publie = timezone.localdate(article.created_at)
    LectureJour.objects.create(post=article, jour=publie, nb=4)
    debut = statistiques()["debuts"][0]
    assert debut["jours"][0] == 4 and debut["total"] == 4 and debut["en_cours"]


@pytest.mark.django_db
def test_page_statistiques_admin(admin_client, client):
    article = _post("Le phoque du port")
    LectureJour.objects.create(post=article, jour=timezone.localdate(), nb=3)
    url = reverse("admin:core_lecturejour_statistiques")
    page = admin_client.get(url, {"tri": "-total"}).content.decode()
    assert "Statistiques de lecture" in page and "Le phoque du port" in page
    assert "Statistiques de lecture" in admin_client.get(
        reverse("admin:core_lecturejour_changelist")).content.decode()
    assert client.get(url).status_code == 302


# ------------------------------------------------------------------ import Azure

@pytest.mark.django_db
def test_import_csv_garde_le_maximum_et_ignore_l_inconnu():
    article = _post("Le port")
    LectureJour.objects.create(post=article, jour="2026-11-30", nb=9)
    csv = (
        "﻿jour,chemin,vues\n"
        f"2026-11-29,/post/{article.pk}/,4\n"
        f"2026-11-30T00:00:00Z,/post/{article.pk}/,6\n"  # inférieur au compteur : on garde 9
        "2026-11-30,/post/99999/,3\n"                   # article inconnu
        "2026-11-30,/posts/,40\n"                       # pas un article
        "pas une date,/post/1/,2\n"
    )
    assert importer_csv(csv.encode("utf-8")) == (2, 3)
    assert importer_csv(csv.encode("utf-8")) == (2, 3)  # réimport sans effet
    assert dict(LectureJour.objects.values_list("jour", "nb")) == {
        timezone.datetime(2026, 11, 29).date(): 4, timezone.datetime(2026, 11, 30).date(): 9}


@pytest.mark.django_db
def test_import_depuis_l_admin(admin_client, client):
    article = _post("Le port")
    url = reverse("admin:core_lecturejour_importer")
    assert "pageViews" in admin_client.get(url).content.decode()

    contenu = f"jour,chemin,vues\n2026-11-29,/post/{article.pk}/,4\n".encode()
    fichier = SimpleUploadedFile("export.csv", contenu, content_type="text/csv")
    reponse = admin_client.post(url, {"fichier": fichier}, follow=True)
    assert "1 ligne(s) importée(s), 0 ignorée(s)" in reponse.content.decode()
    assert _lectures(article) == 4

    assert client.get(url).status_code == 302  # visiteur non connecté : page de connexion
