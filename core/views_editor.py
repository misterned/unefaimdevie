"""
Envoi d'images depuis l'éditeur de texte (Quill) : l'image est enregistrée dans le
stockage des médias (Azure Blob en production) et son URL est renvoyée à l'éditeur.
"""
import io
import uuid

from django.contrib.auth.mixins import UserPassesTestMixin
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import JsonResponse
from django.utils import timezone
from django.views import View
from PIL import Image, ImageOps, UnidentifiedImageError

from .services import user_is_animateur

MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_WIDTH = 1600
FORMATS = {"JPEG": "jpg", "PNG": "png", "GIF": "gif", "WEBP": "webp"}


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


class EditorImageUploadView(UserPassesTestMixin, View):
    raise_exception = True  # 403 au lieu d'une redirection vers la connexion

    def test_func(self):
        return user_is_animateur(self.request.user)

    def post(self, request, *args, **kwargs):
        upload = request.FILES.get("image")
        if upload is None:
            return _error("Aucun fichier reçu.")
        if upload.size > MAX_UPLOAD_BYTES:
            return _error("Image trop lourde (8 Mo maximum).")

        data = upload.read()
        try:
            with Image.open(io.BytesIO(data)) as probe:
                probe.verify()
            image = Image.open(io.BytesIO(data))
        except (UnidentifiedImageError, OSError, SyntaxError):
            return _error("Ce fichier n'est pas une image valide.")

        fmt = image.format
        if fmt not in FORMATS:
            return _error("Format accepté : JPEG, PNG, GIF ou WebP.")

        # Les GIF sont gardés tels quels (animation) ; les autres sont redressés et réduits.
        if fmt != "GIF":
            image = ImageOps.exif_transpose(image)
            if image.width > MAX_WIDTH:
                height = round(image.height * MAX_WIDTH / image.width)
                image = image.resize((MAX_WIDTH, height), Image.LANCZOS)
            if fmt == "JPEG" and image.mode not in ("RGB", "L"):
                image = image.convert("RGB")
            buffer = io.BytesIO()
            options = {"quality": 85, "optimize": True} if fmt in ("JPEG", "WEBP") else {}
            image.save(buffer, format=fmt, **options)
            data = buffer.getvalue()

        name = f"posts/body/{timezone.now():%Y/%m}/{uuid.uuid4().hex}.{FORMATS[fmt]}"
        saved = default_storage.save(name, ContentFile(data))
        return JsonResponse({"url": default_storage.url(saved)})
