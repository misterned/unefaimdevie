"""
Règles de la chasse au trésor : ouverture des étapes, distance, points, progression.

La progression est gardée dans la session du visiteur (pas de compte). Les coordonnées et la
réponse d'une étape ne quittent le serveur qu'une fois l'étape terminée.
"""
import math

from django.utils import timezone

from .models import Post
from .statistiques import noter_etape, noter_partie_finie, visiteur_a_compter

ESSAIS_AVANT_SOLUTION = 5
DUREE_SESSION = 180 * 24 * 3600  # les étapes s'ouvrent au fil des épisodes, sur des semaines
CLE = "jeux"


def distance(lat1, lon1, lat2, lon2):
    """Distance en mètres entre deux points (formule de haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371008.8 * math.asin(min(1, math.sqrt(a)))


def lire_point(donnees):
    """(latitude, longitude) envoyées par le joueur, ou None si elles ne valent rien."""
    try:
        lat, lon = float(donnees.get("lat", "")), float(donnees.get("lon", ""))
    except ValueError:
        return None
    # Une comparaison avec NaN est fausse : « nan » et « inf » sont refusés ici aussi.
    return (lat, lon) if -90 <= lat <= 90 and -180 <= lon <= 180 else None


def est_ouverte(etape, maintenant=None):
    if not etape.prete or None in (etape.lieu.latitude, etape.lieu.longitude):
        return False
    if etape.article and etape.article.status != Post.Status.PUBLISHED:
        return False
    return not etape.ouverte_le or etape.ouverte_le <= (maintenant or timezone.now())


def points(suivi):
    """100 points, moins 10 par essai raté et 15 par indice ; 20 au minimum."""
    return max(20, 100 - 10 * suivi["rates"] - 15 * suivi["indices"])


def commentaire(metres, grave):
    if metres < 150:
        return ("Vous êtes tout près." if grave
                else "Tu brûles ! Gogo regarde ailleurs en sifflotant.")
    if metres < 500:
        return "Vous vous rapprochez." if grave else "Tu tiédis. Gogo n'a pas cligné de l'œil."
    return "Ce n'est pas ici." if grave else "Tu es à Piriac. Enfin, presque. Cherche encore."


def fausse_piste(etape, point):
    """Message de la fausse piste la plus proche du clic, ou None s'il n'y en a pas."""
    trouvees = []
    for piste in etape.fausses_pistes.select_related("lieu"):
        if None in (piste.lieu.latitude, piste.lieu.longitude):
            continue
        metres = distance(*point, float(piste.lieu.latitude), float(piste.lieu.longitude))
        if metres <= piste.rayon:
            trouvees.append((metres, piste.message))
    return min(trouvees)[1] if trouvees else None


class Partie:
    """La partie d'un visiteur sur un parcours."""

    def __init__(self, request, parcours, apercu=False):
        self.request = request
        self.parcours = parcours
        self.apercu = apercu  # animateur ou admin : toutes les étapes sont ouvertes, pour essayer
        self.etapes = list(parcours.etapes.select_related("lieu", "article"))
        self._suivis = request.session.get(CLE, {}).get(str(parcours.pk), {})
        # Statistiques de l'admin : ni les animateurs, ni les robots.
        self.compter = not apercu and visiteur_a_compter(request)

    def suivi(self, etape):
        vide = {"rates": 0, "indices": 0, "fin": "", "message": "", "point": None}
        return {**vide, **self._suivis.get(str(etape.pk), {})}

    def _noter(self, etape, suivi):
        self._suivis[str(etape.pk)] = suivi
        session = self.request.session
        session[CLE] = {**session.get(CLE, {}), str(self.parcours.pk): self._suivis}
        if not self.request.user.is_authenticated:
            session.set_expiry(DUREE_SESSION)

    @property
    def courante(self):
        """Première étape non terminée, ouverte ou non ; None si tout est fini."""
        return next((e for e in self.etapes if not self.suivi(e)["fin"]), None)

    def _stat(self, etape, suivi, **increments):
        """Compte un coup ; `suivi` est l'état de l'étape avant ce coup."""
        if not self.compter:
            return
        if not suivi["rates"] and not suivi["indices"] and not suivi["fin"]:
            increments["joueurs"] = 1  # premier coup du joueur sur cette étape
        noter_etape(etape, **increments)

    def _fin_de_partie(self):
        if self.compter and self.etapes and self.courante is None:
            noter_partie_finie(self.parcours, self.contexte()["total"])

    def ouverte(self, etape):
        if self.apercu:
            return None not in (etape.lieu.latitude, etape.lieu.longitude)
        return est_ouverte(etape)

    def peut_voir_solution(self, etape):
        return self.suivi(etape)["rates"] >= ESSAIS_AVANT_SOLUTION

    def indices(self, etape):
        return [i for i in (etape.indice_1, etape.indice_2) if i]

    # ------------------------------------------------------------ coups du joueur

    def essayer(self, etape, point):
        suivi = self.suivi(etape)
        if point is None:
            suivi["message"] = "Choisissez d'abord un point sur la carte."
            return self._noter(etape, suivi)
        avant = dict(suivi)
        metres = distance(*point, float(etape.lieu.latitude), float(etape.lieu.longitude))
        if metres <= etape.rayon:
            suivi.update(fin="trouve", message="", point=None)
            self._stat(etape, avant, essais=1, trouvees=1)
        else:
            piege = fausse_piste(etape, point)
            suivi.update(rates=suivi["rates"] + 1, point=list(point),
                         message=piege or commentaire(metres, etape.ton_grave))
            self._stat(etape, avant, essais=1, fausses_pistes=1 if piege else 0)
        self._noter(etape, suivi)
        if suivi["fin"]:
            self._fin_de_partie()

    def demander_indice(self, etape):
        suivi = self.suivi(etape)
        if suivi["indices"] < len(self.indices(etape)):
            self._stat(etape, suivi, indices=1)
            suivi.update(indices=suivi["indices"] + 1, message="")
            self._noter(etape, suivi)

    def demander_solution(self, etape):
        if self.peut_voir_solution(etape):
            self._stat(etape, self.suivi(etape), solutions=1)
            self._noter(etape, {**self.suivi(etape), "fin": "solution", "message": "",
                                "point": None})
            self._fin_de_partie()

    def recommencer(self):
        parties = self.request.session.get(CLE, {})
        if parties.pop(str(self.parcours.pk), None) is not None:
            self.request.session[CLE] = parties
        self._suivis = {}

    # ------------------------------------------------------------ affichage

    def contexte(self):
        """Tout ce que la page affiche : complet pour les étapes finies, sans réponse sinon."""
        finies, total = [], 0
        for etape in self.etapes:
            suivi = self.suivi(etape)
            if not suivi["fin"]:
                break
            gagnes = points(suivi) if suivi["fin"] == "trouve" else 0
            if not etape.ton_grave:
                total += gagnes
            article = etape.article
            finies.append({
                "etape": etape, "trouve": suivi["fin"] == "trouve", "points": gagnes,
                "article": article if article and article.status == Post.Status.PUBLISHED
                else None,
            })
        contexte = {
            "parcours": self.parcours, "apercu": self.apercu, "finies": finies,
            "nb_etapes": len(self.etapes), "total": total,
            "carte": {"trouves": [
                {"nom": f["etape"].reponse, "lat": float(f["etape"].lieu.latitude),
                 "lon": float(f["etape"].lieu.longitude)}
                for f in finies
                if None not in (f["etape"].lieu.latitude, f["etape"].lieu.longitude)
            ]},
        }
        etape = self.courante
        if etape is None:
            return {**contexte, "termine": bool(self.etapes)}
        if not self.ouverte(etape):
            return {**contexte, "attente": True, "numero": len(finies) + 1}
        suivi = self.suivi(etape)
        contexte["carte"]["essai"] = suivi["point"]
        return {
            **contexte,
            "numero": len(finies) + 1,
            "enigme": {
                "pk": etape.pk, "texte": etape.enigme, "corsee": etape.enigme_corsee,
                "grave": etape.ton_grave, "message": suivi["message"],
                "rates": suivi["rates"],
                "indices": self.indices(etape)[:suivi["indices"]],
                "reste_indice": suivi["indices"] < len(self.indices(etape)),
                "solution": self.peut_voir_solution(etape),
                "image": etape.image if etape.image and not etape.image_apres else None,
                "credit": etape.image_credit,
            },
        }
