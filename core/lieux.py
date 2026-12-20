"""
Lieux de la carte : uniquement les lieux visibles et les articles publiés.
"""
from django.db.models import Prefetch

from .models import Lieu, Post

NOTES_ACCES = {
    Lieu.Acces.RUE: "À regarder depuis la rue.",
    Lieu.Acces.PRIVE: "Propriété privée, à regarder depuis la voie publique.",
}
NOTES_PRECISION = {
    Lieu.Precision.RUE: "Emplacement à la rue près.",
    Lieu.Precision.QUARTIER: "Emplacement au quartier près.",
}


def lieux_de_la_carte(lieux):
    """Données publiques des lieux, prêtes pour la page et pour son JSON.

    Rien d'un lieu masqué ni d'un article en brouillon ne doit sortir d'ici : tout ce que
    renvoie cette fonction se lit dans le code source de la page.
    """
    publies = Prefetch(
        "articles",
        queryset=Post.objects.filter(status=Post.Status.PUBLISHED).only("pk", "title", "slug"),
        to_attr="articles_publies",
    )
    return [
        {
            "nom": lieu.nom,
            "lat": float(lieu.latitude),
            "lon": float(lieu.longitude),
            "epoque": lieu.epoque,
            "description": lieu.description,
            "note": " ".join(filter(None, (
                NOTES_PRECISION.get(lieu.precision), NOTES_ACCES.get(lieu.acces)))),
            "articles": [
                {"titre": post.title, "url": post.get_absolute_url()}
                for post in lieu.articles_publies
            ],
        }
        for lieu in lieux.filter(publie=True).prefetch_related(publies)
    ]
