"""
Référencement : description, aperçus de partage (Open Graph) et données structurées (JSON-LD).

Le context processor `seo` fournit des valeurs par défaut à toutes les pages ; une vue
les remplace en mettant les mêmes clés (page_*) dans son contexte.
"""
import json

from django.conf import settings
from django.utils.safestring import mark_safe

from .summarize import extrait_article

NOM_DU_SITE = "Une faim de vie au Croisic"
DESCRIPTION_DU_SITE = (
    "Une faim de vie au Croisic : le webzine d'humour et d'eau salée. Histoires, "
    "personnages, patrimoine et vie locale du Croisic, en Loire-Atlantique."
)
LOGO = "/static/core/images/logo.png"


def url_absolue(chemin):
    if not chemin or chemin.startswith(("http://", "https://")):
        return chemin
    return f"{settings.SITE_URL}{chemin}"


def _jsonld(donnees):
    # « </ » échappé : le JSON ne peut pas refermer la balise <script>.
    return mark_safe(json.dumps(donnees, ensure_ascii=False).replace("</", "<\\/"))


def _editeur():
    return {"@type": "Organization", "name": NOM_DU_SITE, "url": settings.SITE_URL,
            "logo": {"@type": "ImageObject", "url": url_absolue(LOGO)}}


def seo(request):
    """Context processor : valeurs par défaut pour toutes les pages."""
    return {
        "SITE_URL": settings.SITE_URL,
        "page_title": NOM_DU_SITE,
        "page_description": DESCRIPTION_DU_SITE,
        "page_canonical": url_absolue(request.path),
        "page_image": url_absolue(LOGO),
        "page_type": "website",
        "page_robots": "",
        "page_jsonld": "",
    }


def description_article(post, longueur=160):
    texte = " ".join((post.resume or "").split())
    if texte:
        return texte if len(texte) <= longueur else extrait_article(f"<p>{texte}</p>", longueur)
    return extrait_article(post.body, longueur)


def contexte_article(post):
    description = description_article(post)
    url = url_absolue(post.get_absolute_url())
    image = url_absolue(post.image.url) if post.image else url_absolue(LOGO)
    article = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": post.title[:110],
        "description": description,
        "image": [image],
        "datePublished": post.created_at.isoformat(),
        "dateModified": post.updated_at.isoformat(),
        "mainEntityOfPage": url,
        "inLanguage": "fr-FR",
        "author": {"@type": "Organization", "name": NOM_DU_SITE, "url": settings.SITE_URL},
        "publisher": _editeur(),
    }
    if post.category:
        article["articleSection"] = str(post.category)
    return {
        "page_title": post.title,
        "page_description": description,
        "page_canonical": url,
        "page_image": image,
        "page_type": "article",
        "page_jsonld": _jsonld(article),
    }


def contexte_accueil():
    return {"page_jsonld": _jsonld({
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": NOM_DU_SITE,
        "url": settings.SITE_URL,
        "description": DESCRIPTION_DU_SITE,
        "inLanguage": "fr-FR",
        "publisher": _editeur(),
        "potentialAction": {
            "@type": "SearchAction",
            "target": f"{settings.SITE_URL}/posts/?q={{search_term_string}}",
            "query-input": "required name=search_term_string",
        },
    })}
