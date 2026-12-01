"""
Nettoyage du HTML saisi dans l'éditeur (Quill) pour empêcher l'injection de code (XSS).
Seules les balises produites par l'éditeur sont conservées ; scripts, styles,
attributs on* et liens javascript: sont supprimés.
"""
from urllib.parse import urlparse

import nh3

_TEXT_TAGS = {"p", "br", "strong", "b", "em", "i", "u", "s", "ol", "ul", "li", "a", "span"}
_DROP_WITH_CONTENT = {"script", "style"}
_COMMON_ATTRS = {
    "a": {"href", "target", "title"},
    "p": {"class"},
    "li": {"class"},
    "span": {"class"},
}

# Corps d'article : texte riche + titres, citations et images.
POST_TAGS = _TEXT_TAGS | {"h2", "h3", "blockquote", "img"}
POST_ATTRS = {
    **_COMMON_ATTRS,
    "h2": {"class"},
    "h3": {"class"},
    "img": {"src", "alt", "width", "height"},
}

# Texte des publicités (soumis par des visiteurs) : texte simple, pas d'image.
AD_TAGS = _TEXT_TAGS


def clean_post_html(html: str) -> str:
    if not html:
        return html
    return nh3.clean(
        html,
        tags=POST_TAGS,
        clean_content_tags=_DROP_WITH_CONTENT,
        attributes=POST_ATTRS,
        url_schemes={"http", "https", "mailto"},
    )


def clean_ad_html(html: str) -> str:
    if not html:
        return html
    return nh3.clean(
        html,
        tags=AD_TAGS,
        clean_content_tags=_DROP_WITH_CONTENT,
        attributes=_COMMON_ATTRS,
        url_schemes={"http", "https", "mailto"},
    )


POWERBI_HOSTS = {"app.powerbi.com", "msit.powerbi.com"}


def _powerbi_src_filter(tag, attr, value):
    if tag == "iframe" and attr == "src":
        parsed = urlparse(value)
        if parsed.scheme != "https" or parsed.hostname not in POWERBI_HOSTS:
            return None
    return value


def clean_powerbi_embed(html: str) -> str:
    """N'autorise qu'une iframe pointant vers Power BI."""
    if not html:
        return html
    return nh3.clean(
        html,
        tags={"iframe"},
        clean_content_tags=_DROP_WITH_CONTENT,
        attributes={
            "iframe": {"src", "title", "width", "height", "frameborder", "allowfullscreen"}
        },
        attribute_filter=_powerbi_src_filter,
        url_schemes={"https"},
    )
