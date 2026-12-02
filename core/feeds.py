"""Flux RSS des derniers articles publiés : /rss/."""
import mimetypes

from django.contrib.syndication.views import Feed
from django.utils.feedgenerator import Rss201rev2Feed

from .models import Post
from .seo import DESCRIPTION_DU_SITE, NOM_DU_SITE, description_article, url_absolue


class DerniersArticles(Feed):
    feed_type = Rss201rev2Feed
    title = NOM_DU_SITE
    link = "/"
    description = DESCRIPTION_DU_SITE
    language = "fr"

    def items(self):
        return (Post.objects.filter(status=Post.Status.PUBLISHED)
                .select_related("category").order_by("-created_at")[:20])

    def item_title(self, item):
        return item.title

    def item_description(self, item):
        return description_article(item, longueur=400)

    def item_pubdate(self, item):
        return item.created_at

    def item_updateddate(self, item):
        return item.updated_at

    def item_categories(self, item):
        return [str(item.category)] if item.category else []

    def item_enclosure_url(self, item):
        return url_absolue(item.image.url) if item.image else None

    def item_enclosure_length(self, item):
        return 0  # taille inconnue sans interroger le stockage ; 0 est admis

    def item_enclosure_mime_type(self, item):
        if not item.image:
            return None
        return mimetypes.guess_type(item.image.name)[0] or "image/jpeg"
