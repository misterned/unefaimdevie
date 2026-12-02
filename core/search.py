"""
Recherche dans les articles et articles liés.

La recherche ignore les accents, les majuscules et le HTML (« eolienne » trouve
« Éolienne »). Elle est faite en Python : avec une centaine d'articles c'est
instantané et cela évite les limites de SQLite (accents, majuscules non ASCII).
"""
import html
import unicodedata

from django.db.models import Case, IntegerField, When
from django.utils.html import strip_tags

from .models import Post

POIDS_TITRE, POIDS_CATEGORIE, POIDS_RESUME = 10, 5, 3


def normaliser(texte):
    texte = html.unescape(strip_tags(texte or "")).replace("’", "'").lower()
    decompose = unicodedata.normalize("NFKD", texte)
    return "".join(c for c in decompose if not unicodedata.combining(c))


def mots_recherches(requete):
    return [mot for mot in normaliser(requete).split() if len(mot) >= 2]


def rechercher(queryset, requete):
    """Filtre `queryset` : tous les mots doivent apparaître ; les plus pertinents d'abord."""
    mots = mots_recherches(requete)
    if not mots:
        return queryset.none()
    scores = {}
    lignes = queryset.values_list("pk", "title", "category__nom", "resume", "body")
    for pk, titre, categorie, resume, body in lignes:
        titre, categorie, resume = normaliser(titre), normaliser(categorie), normaliser(resume)
        tout = " ".join([titre, categorie, resume, normaliser(body)])
        if all(mot in tout for mot in mots):
            scores[pk] = sum(
                POIDS_TITRE * (mot in titre) + POIDS_CATEGORIE * (mot in categorie)
                + POIDS_RESUME * (mot in resume) + 1
                for mot in mots
            )
    if not scores:
        return queryset.none()
    rang = Case(*[When(pk=pk, then=score) for pk, score in scores.items()],
                output_field=IntegerField())
    return queryset.filter(pk__in=scores).annotate(pertinence=rang).order_by(
        "-pertinence", "-created_at")


def articles_lies(post, nombre=3):
    """Articles publiés de la même catégorie, complétés par la même rubrique puis les récents."""
    publies = (Post.objects.filter(status=Post.Status.PUBLISHED).exclude(pk=post.pk)
               .select_related("category").order_by("-created_at"))
    choisis = []
    filtres = []
    if post.category_id:
        filtres.append({"category_id": post.category_id})
        if post.category.rubrique_id:
            filtres.append({"category__rubrique_id": post.category.rubrique_id})
    filtres.append({})
    for filtre in filtres:
        if len(choisis) >= nombre:
            break
        deja = [p.pk for p in choisis]
        choisis += list(publies.filter(**filtre).exclude(pk__in=deja)[: nombre - len(choisis)])
    return choisis
