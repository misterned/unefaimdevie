"""
Middlewares du site : sonde de santé Azure et redirection www → domaine principal.
"""
from django.http import HttpResponse, HttpResponsePermanentRedirect


class AzureHealthCheckMiddleware:
    """
    Répond 200 OK à la sonde de santé interne d'Azure App Service
    (/robots933456.txt) avant que SecurityMiddleware ne valide ALLOWED_HOSTS.
    Sans ce middleware, Django lève DisallowedHost car la sonde utilise
    l'IP interne du conteneur (169.254.x.x) comme header Host.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/robots933456.txt":
            return HttpResponse("ok", content_type="text/plain")
        return self.get_response(request)


class RedirectWwwMiddleware:
    """
    Redirige www.unefaimdevie.fr vers unefaimdevie.fr (301, même chemin) : une seule
    adresse pour le site, ce que préfèrent les moteurs de recherche.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.META.get("HTTP_HOST", "").lower()
        if host.startswith("www."):
            return HttpResponsePermanentRedirect(
                f"https://{host[4:]}{request.get_full_path()}"
            )
        return self.get_response(request)
