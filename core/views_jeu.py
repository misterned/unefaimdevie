"""
Page de la chasse au trésor. Chaque coup est un formulaire suivi d'une redirection.
"""
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from .jeu import Partie, lire_point
from .models import Parcours
from .services import user_is_animateur


@method_decorator(never_cache, name="dispatch")
class JeuView(TemplateView):
    template_name = "jeu.html"

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        animateur = user_is_animateur(request.user)
        self.parcours = get_object_or_404(Parcours, slug=kwargs["slug"])
        if not self.parcours.publie and not animateur:
            raise Http404
        self.partie = Partie(request, self.parcours, apercu=animateur)

    def get_context_data(self, **kwargs):
        contexte = {**super().get_context_data(**kwargs), **self.partie.contexte()}
        contexte["page_title"] = f"{self.parcours.titre} — Une faim de vie au Croisic"
        contexte["page_description"] = " ".join(self.parcours.introduction.split())[:160] or (
            "Une chasse au trésor dans Le Croisic, à jouer sur la carte avec Gogo.")
        if not self.parcours.publie:
            contexte["page_robots"] = "noindex,nofollow"
        return contexte

    def post(self, request, *args, **kwargs):
        partie, action = self.partie, request.POST.get("action")
        etape = partie.courante
        if action == "recommencer":
            partie.recommencer()
        # L'étape visée doit être celle en cours et ouverte : un double clic, un vieil onglet
        # ou une étape sautée ne changent rien.
        elif (etape and str(etape.pk) == request.POST.get("etape") and partie.ouverte(etape)):
            if action == "essai":
                partie.essayer(etape, lire_point(request.POST))
            elif action == "indice":
                partie.demander_indice(etape)
            elif action == "solution":
                partie.demander_solution(etape)
        return HttpResponseRedirect(f"{self.parcours.get_absolute_url()}#jeu")
