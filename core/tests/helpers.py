from core.models import Categorie


def cat(nom="Divers"):
    """Renvoie la catégorie `nom`, créée si besoin."""
    return Categorie.objects.get_or_create(nom=nom)[0]
