"""
Lectures des articles : comptage par le site, classement « Les préférés des affamés »
et import des statistiques exportées d'Azure Application Insights.

Une lecture = un visiteur (navigateur) qui ouvre un article publié, une fois par jour.
Ne comptent pas : les robots, les préchargements, les animateurs/admins connectés.
"""
import csv
import io
import re
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from .models import LectureJour, Post
from .services import user_is_animateur

COOKIE = "lus"
ROBOTS = re.compile(
    r"bot|crawl|spider|slurp|facebookexternalhit|preview|curl|wget|python|headless|"
    r"lighthouse|monitor",
    re.IGNORECASE,
)
CHEMIN_ARTICLE = re.compile(r"^/post/(\d+)/?$")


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
        with transaction.atomic():
            incrementer(post, aujourdhui)
    except IntegrityError:  # deux visites simultanées ont créé la ligne du jour
        incrementer(post, aujourdhui)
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
