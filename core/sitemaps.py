from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Lieu, Parcours, Post, Rubrique


class PostSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return Post.objects.filter(status=Post.Status.PUBLISHED)

    def lastmod(self, obj):
        return obj.updated_at


class PagesSitemap(Sitemap):
    """Accueil et pages de liste."""
    changefreq = "daily"

    def items(self):
        pages = ["home", "post-list", "ad-list"]
        if Lieu.objects.filter(publie=True).exists():
            pages.append("carte")
        return pages

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return 1.0 if item == "home" else 0.6


class RubriquesSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return Rubrique.objects.filter(dans_menu=True)

    def location(self, item):
        return f"{reverse('post-list')}?groupe={item.slug}"


class JeuxSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.6

    def items(self):
        return Parcours.objects.filter(publie=True)
