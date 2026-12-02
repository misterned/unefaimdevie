"""
Images de couverture allégées : JPEG progressif, 1600 px de large au plus.

L'original reste dans le stockage ; le champ image pointe ensuite vers la version
allégée, rangée dans un sous-dossier « opt/ ».
"""
import io
import logging
import posixpath

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

LARGEUR_MAX = 1600
QUALITE = 82
DEJA_LEGERE = 400 * 1024  # un JPEG déjà petit et pas trop large est gardé tel quel


def est_optimisee(nom):
    return "/opt/" in f"/{nom or ''}"


def optimiser(fichier):
    """Crée la version allégée de `fichier` (FieldFile). Renvoie son nom, ou None."""
    if not fichier or est_optimisee(fichier.name):
        return None
    stockage = fichier.storage
    with stockage.open(fichier.name, "rb") as f:
        donnees = f.read()
    try:
        image = Image.open(io.BytesIO(donnees))
        image.load()
    except (UnidentifiedImageError, OSError):
        return None
    if image.format == "GIF" and getattr(image, "is_animated", False):
        return None
    if image.format == "JPEG" and image.width <= LARGEUR_MAX and len(donnees) <= DEJA_LEGERE:
        return None

    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        fond = Image.new("RGB", image.size, "white")
        fond.paste(image, mask=image.getchannel("A"))
        image = fond
    elif image.mode != "RGB":
        image = image.convert("RGB")
    if image.width > LARGEUR_MAX:
        hauteur = round(image.height * LARGEUR_MAX / image.width)
        image = image.resize((LARGEUR_MAX, hauteur), Image.LANCZOS)

    tampon = io.BytesIO()
    image.save(tampon, format="JPEG", quality=QUALITE, optimize=True, progressive=True)
    dossier, nom = posixpath.split(fichier.name)
    racine = posixpath.splitext(nom)[0]
    return stockage.save(posixpath.join(dossier, "opt", f"{racine}.jpg"),
                         ContentFile(tampon.getvalue()))


def optimiser_champ(instance, champ="image"):
    """Remplace l'image de `instance` par sa version allégée (sans relancer save())."""
    fichier = getattr(instance, champ)
    try:
        nouveau = optimiser(fichier)
    except Exception:  # une image ratée ne doit jamais bloquer la publication
        logger.exception("Optimisation de l'image impossible : %s", fichier.name)
        return None
    if nouveau:
        type(instance).objects.filter(pk=instance.pk).update(**{champ: nouveau})
        fichier.name = nouveau
    return nouveau
