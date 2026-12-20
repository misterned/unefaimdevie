"""
Définition des routes principales du projet Django (urls.py).
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path, re_path
from django.views.generic import TemplateView
from django.views.static import serve
"""
Point d'entrée WSGI pour le déploiement du projet Django.
"""

from core.feeds import DerniersArticles
from core.sitemaps import JeuxSitemap, PagesSitemap, PostSitemap, RubriquesSitemap
from core.views import HomeView

sitemaps = {
    "pages": PagesSitemap,
    "rubriques": RubriquesSitemap,
    "posts": PostSitemap,
    "jeux": JeuxSitemap,
}

uses_filesystem_media = (
    settings.STORAGES.get("default", {}).get("BACKEND")
    == "django.core.files.storage.FileSystemStorage"
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", HomeView.as_view(), name="home"),
    path("", include("core.urls")),
    path(
        "espace-animateur/connexion/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "sitemap.xml",
        sitemap,
        {"sitemaps": sitemaps},
        name="django.contrib.sitemaps.views.sitemap",
    ),
    path(
        "robots.txt",
        TemplateView.as_view(template_name="robots.txt", content_type="text/plain"),
        name="robots-txt",
    ),
    path("rss/", DerniersArticles(), name="rss"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif uses_filesystem_media:
    # Filesystem fallback only when local media storage is configured.
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
