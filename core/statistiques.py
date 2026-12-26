"""
Statistiques réservées à l'admin : jeu de Gogo et page Carte.

Rien sur le visiteur n'est gardé : seulement des compteurs (et le score d'une partie finie).
Ne comptent pas : les robots, les préchargements, les animateurs et admins connectés.
Une base occupée fait perdre un compte, jamais la page du visiteur.
"""
import logging

from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import F
from django.urls import Resolver404, resolve
from django.utils import timezone

from .lectures import ROBOTS
from .models import ClicCarteJour, PartieFinie, StatEtape, VisiteCarteJour
from .services import user_is_animateur

logger = logging.getLogger(__name__)

COOKIE_CARTE = "carte_vue"
# Posé par la page Carte au moment du clic, lu à l'arrivée sur la page visée.
COOKIE_CLIC = "carte_clic"
# Pages vers lesquelles un clic depuis la carte est compté.
CIBLES = {"post-detail", "post-detail-court", "jeu", "post-list"}


def visiteur_a_compter(request):
    if user_is_animateur(request.user):
        return False
    agent = request.META.get("HTTP_USER_AGENT", "")
    if not agent or ROBOTS.search(agent):
        return False
    prechargement = (request.META.get("HTTP_PURPOSE", "")
                     + request.META.get("HTTP_SEC_PURPOSE", "")).lower()
    return "prefetch" not in prechargement


def _ajouter(modele, cles, **increments):
    """Ajoute `increments` à la ligne `cles` de `modele`, créée au besoin."""
    def faire():
        ligne, _ = modele.objects.get_or_create(**cles)
        modele.objects.filter(pk=ligne.pk).update(
            **{champ: F(champ) + n for champ, n in increments.items()})
    try:
        try:
            with transaction.atomic():
                faire()
        except IntegrityError:  # deux visites simultanées ont créé la ligne
            faire()
    except DatabaseError:
        logger.warning("Statistique perdue (%s) : base occupée", modele.__name__, exc_info=True)


# ---------------------------------------------------------------- jeu

def noter_etape(etape, **increments):
    _ajouter(StatEtape, {"etape": etape}, **increments)


def noter_partie_finie(parcours, score):
    try:
        PartieFinie.objects.create(parcours=parcours, score=score)
    except DatabaseError:
        logger.warning("Partie finie non comptée : base occupée", exc_info=True)


# ---------------------------------------------------------------- page Carte

def compter_visite_carte(request, response):
    """Compte un visiteur par navigateur et par jour."""
    if request.method != "GET" or not visiteur_a_compter(request):
        return response
    jour = f"{timezone.localdate():%Y%m%d}"
    if request.COOKIES.get(COOKIE_CARTE) == jour:
        return response
    _ajouter(VisiteCarteJour, {"jour": timezone.localdate()}, visites=1)
    response.set_cookie(COOKIE_CARTE, jour, max_age=2 * 24 * 3600, samesite="Lax",
                        secure=request.is_secure(), httponly=True)
    return response


def cible_valide(chemin):
    """Chemin d'une page du site comptée depuis la carte, ou None."""
    if not chemin or len(chemin) > 200 or not chemin.startswith("/") or chemin.startswith("//"):
        return None
    chemin = chemin.split("#")[0].split("?")[0]
    try:
        nom = resolve(chemin).url_name
    except Resolver404:
        return None
    return chemin if nom in CIBLES else None


def compter_clic_carte(request):
    """Enregistre un clic envoyé par la page Carte. Renvoie True s'il est compté."""
    cible = cible_valide(request.POST.get("cible", ""))
    origine = request.POST.get("origine", "")
    if origine not in ClicCarteJour.Origine.values:
        origine = ClicCarteJour.Origine.AUTRE
    if cible is None or not visiteur_a_compter(request):
        return False
    _ajouter(ClicCarteJour, {"jour": timezone.localdate(), "cible": cible, "origine": origine},
             nb=1)
    return True


class ClicCarteMiddleware:
    """
    Compte le clic à l'arrivée sur la page visée, d'après le cookie posé par la page Carte.

    Plus sûr qu'un envoi au moment du clic, que certains téléphones (navigateurs intégrés aux
    applications, Safari) abandonnent quand la page change aussitôt.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        origine = request.COOKIES.get(COOKIE_CLIC)
        if not origine or request.method != "GET" or response.status_code != 200:
            return response  # une redirection garde le cookie pour la page finale
        if origine not in ClicCarteJour.Origine.values:
            origine = ClicCarteJour.Origine.AUTRE
        cible = cible_valide(request.path)
        if cible is not None and visiteur_a_compter(request):
            _ajouter(ClicCarteJour,
                     {"jour": timezone.localdate(), "cible": cible, "origine": origine}, nb=1)
        response.delete_cookie(COOKIE_CLIC, samesite="Lax")
        return response
