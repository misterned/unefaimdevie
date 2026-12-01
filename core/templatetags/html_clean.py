"""Filtres de template affichant du HTML d'éditeur après nettoyage (remplacent |safe)."""
from django import template
from django.utils.safestring import mark_safe

from core.sanitize import clean_ad_html, clean_post_html, clean_powerbi_embed

register = template.Library()


@register.filter
def clean_post(value):
    return mark_safe(clean_post_html(value or ""))


@register.filter
def clean_ad(value):
    return mark_safe(clean_ad_html(value or ""))


@register.filter
def clean_powerbi(value):
    return mark_safe(clean_powerbi_embed(value or ""))
