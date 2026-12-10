"""
Lectures des articles : comptage par le site, classement « Les préférés des affamés »
et import des statistiques exportées d'Azure Application Insights.

Une lecture = un visiteur (navigateur) qui ouvre un article publié, une fois par jour.
Ne comptent pas : les robots, les préchargements, les animateurs/admins connectés.
"""
import csv
import io
import logging
import re
from datetime import timedelta

from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import LectureJour, Post
from .services import user_is_animateur

logger = logging.getLogger(__name__)

COOKIE = "lus"
ROBOTS = re.compile(
    r"bot|crawl|spider|slurp|facebookexternalhit|preview|curl|wget|python|headless|"
    r"lighthouse|monitor",
    re.IGNORECASE,
)
CHEMIN_ARTICLE = re.compile(r"^/post/(\d+)(?:/[^/]+)?/?$")


# ---------------------------------------------------------------- comptage

def _deja_lus(request, aujourdhui):
    """Articles déjà comptés aujourd'hui pour ce navigateur (cookie « AAAAMMJJ:1,2 »)."""
    valeur = request.COOKIES.get(COOKIE, "")
    jour, _, ids = valeur.partition(":")
    if jour != f"{aujourdhui:%Y%m%d}":
        return set()
    return {int(i) for i in ids.split(",") if i.isdigit()}


def _est_a_compter(request, post):
    if request.method != "GET" or post.status != Post.Status.PUBLISHED:
        return False
    if user_is_animateur(request.user):
        return False
    if ROBOTS.search(request.META.get("HTTP_USER_AGENT", "")) or not request.META.get(
            "HTTP_USER_AGENT"):
        return False
    prechargement = (request.META.get("HTTP_PURPOSE", "") + request.META.get(
        "HTTP_SEC_PURPOSE", "")).lower()
    return "prefetch" not in prechargement


def incrementer(post, jour, nombre=1):
    ligne, _ = LectureJour.objects.get_or_create(post=post, jour=jour)
    LectureJour.objects.filter(pk=ligne.pk).update(nb=F("nb") + nombre)


def compter_lecture(request, response, post):
    """Compte la lecture de `post` si elle doit l'être, et met à jour le cookie."""
    if not _est_a_compter(request, post):
        return response
    aujourdhui = timezone.localdate()
    lus = _deja_lus(request, aujourdhui)
    if post.pk in lus:
        return response
    try:
        try:
            with transaction.atomic():
                incrementer(post, aujourdhui)
        except IntegrityError:  # deux visites simultanées ont créé la ligne du jour
            incrementer(post, aujourdhui)
    except DatabaseError:
        # Base occupée (SQLite « database is locked ») : on perd une lecture, mais la page
        # s'affiche. Sans cela, visiteurs et Google recevaient une erreur 500.
        logger.warning("Lecture non comptée (article %s) : base occupée", post.pk, exc_info=True)
        return response
    lus.add(post.pk)
    minuit = timezone.localtime().replace(hour=23, minute=59, second=59)
    secondes = max(int((minuit - timezone.localtime()).total_seconds()), 60)
    response.set_cookie(
        COOKIE, f"{aujourdhui:%Y%m%d}:{','.join(map(str, sorted(lus)))}",
        max_age=secondes, samesite="Lax", httponly=True,
        secure=request.is_secure(),
    )
    return response


# ---------------------------------------------------------------- classement

def articles_preferes(nombre=3, jours=30):
    """Articles publiés les plus lus sur les `jours` derniers jours."""
    depuis = timezone.localdate() - timedelta(days=jours - 1)
    return list(
        Post.objects.filter(status=Post.Status.PUBLISHED)
        .annotate(total_lectures=Sum("lectures__nb", filter=Q(lectures__jour__gte=depuis)))
        .filter(total_lectures__gt=0)
        .select_related("category")
        .order_by("-total_lectures", "-created_at")[:nombre]
    )


# ---------------------------------------------------------------- statistiques

PERIODES = {"l7": 7, "l30": 30, "l90": 90}
TRIS = {"titre": "title", "date": "created_at", "l7": "l7", "l30": "l30", "l90": "l90",
        "total": "total"}


def _somme_depuis(jours, aujourdhui):
    depuis = aujourdhui - timedelta(days=jours - 1)
    return Coalesce(Sum("lectures__nb", filter=Q(lectures__jour__gte=depuis)), 0)


def statistiques(tri="-l30", semaines=26, aujourdhui=None):
    """Données de la page « Statistiques de lecture » de l'admin."""
    aujourdhui = aujourdhui or timezone.localdate()
    cle = tri.lstrip("-")
    if cle not in TRIS:
        tri, cle = "-l30", "l30"
    ordre = ("-" if tri.startswith("-") else "") + TRIS[cle]

    articles = list(
        Post.objects.filter(status=Post.Status.PUBLISHED)
        .annotate(total=Coalesce(Sum("lectures__nb"), 0),
                  **{nom: _somme_depuis(j, aujourdhui) for nom, j in PERIODES.items()})
        .select_related("category")
        .order_by(ordre, "-created_at")
    )

    lectures = LectureJour.objects.filter(post__status=Post.Status.PUBLISHED)
    totaux = {nom: lectures.filter(jour__gte=aujourdhui - timedelta(days=j - 1))
              .aggregate(n=Sum("nb"))["n"] or 0 for nom, j in PERIODES.items()}
    totaux["total"] = lectures.aggregate(n=Sum("nb"))["n"] or 0

    # Lectures par semaine (du lundi au dimanche), les plus anciennes d'abord.
    lundi = aujourdhui - timedelta(days=aujourdhui.weekday())
    premier = lundi - timedelta(weeks=semaines - 1)
    par_semaine = {premier + timedelta(weeks=i): 0 for i in range(semaines)}
    for jour, nb in lectures.filter(jour__gte=premier).values_list("jour", "nb"):
        par_semaine[jour - timedelta(days=jour.weekday())] += nb
    maximum = max(par_semaine.values()) or 1
    courbe = [{"debut": debut, "nb": nb, "hauteur": round(100 * nb / maximum)}
              for debut, nb in par_semaine.items()]

    # Démarrage des derniers articles : lectures sur leurs 7 premiers jours.
    debuts = []
    for post in Post.objects.filter(status=Post.Status.PUBLISHED).order_by("-created_at")[:6]:
        publie = timezone.localdate(post.created_at)
        jours = list(post.lectures.filter(jour__gte=publie, jour__lt=publie + timedelta(days=7))
                     .values_list("jour", "nb"))
        par_jour = dict(jours)
        debuts.append({
            "post": post, "publie": publie,
            "jours": [par_jour.get(publie + timedelta(days=i), 0) for i in range(7)],
            "total": sum(par_jour.values()),
            "en_cours": (aujourdhui - publie).days < 7,
        })

    colonnes = []
    for nom, libelle in (("titre", "Article"), ("date", "Publié le"), ("l7", "7 jours"),
                         ("l30", "30 jours"), ("l90", "90 jours"), ("total", "Depuis le début")):
        actif = cle == nom
        descendant = tri.startswith("-")
        if actif:
            lien = nom if descendant else f"-{nom}"
        else:
            lien = nom if nom == "titre" else f"-{nom}"
        colonnes.append({"libelle": libelle, "tri": lien,
                         "fleche": ("▼" if descendant else "▲") if actif else ""})

    return {"articles": articles, "totaux": totaux, "courbe": courbe, "debuts": debuts,
            "tri": tri, "colonnes": colonnes, "max_semaine": max(par_semaine.values())}


# ---------------------------------------------------------------- import Azure

def importer_csv(fichier):
    """Importe un export CSV d'Application Insights (colonnes jour, chemin, vues).

    Pour un jour déjà compté, on garde le maximum : réimporter le même fichier ne change rien.
    Renvoie (lignes importées, lignes ignorées).
    """
    if isinstance(fichier, bytes):
        fichier = fichier.decode("utf-8-sig")
    if isinstance(fichier, str):
        fichier = io.StringIO(fichier)
    lecteur = csv.DictReader(fichier)
    lecteur.fieldnames = [(nom or "").strip().lstrip("﻿").lower()
                          for nom in (lecteur.fieldnames or [])]
    articles = set(Post.objects.values_list("pk", flat=True))
    importees = ignorees = 0
    for ligne in lecteur:
        try:
            jour = _date(ligne["jour"])
            vues = int(float(ligne["vues"]))
            trouve = CHEMIN_ARTICLE.match((ligne["chemin"] or "").strip())
            post_id = int(trouve.group(1)) if trouve else None
        except (KeyError, ValueError, TypeError):
            ignorees += 1
            continue
        if post_id not in articles or vues <= 0:
            ignorees += 1
            continue
        lecture, cree = LectureJour.objects.get_or_create(
            post_id=post_id, jour=jour, defaults={"nb": vues})
        if not cree and lecture.nb < vues:
            lecture.nb = vues
            lecture.save(update_fields=["nb"])
        importees += 1
    return importees, ignorees


def _date(texte):
    """Accepte « 2026-11-30 », « 2026-11-30T00:00:00Z » ou « 30/11/2026 »."""
    texte = (texte or "").strip()
    if re.match(r"^\d{2}/\d{2}/\d{4}", texte):
        jour, mois, annee = texte[:10].split("/")
        texte = f"{annee}-{mois}-{jour}"
    return timezone.datetime.strptime(texte[:10], "%Y-%m-%d").date()
