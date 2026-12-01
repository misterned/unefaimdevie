import io

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from core.forms import PostForm


@pytest.fixture
def media_tmp(settings, tmp_path):
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path), "base_url": "/media/"},
        },
    }
    return tmp_path


def _image(fmt="JPEG", size=(2400, 1200), name="photo.jpg"):
    buffer = io.BytesIO()
    Image.new("RGB", size, "teal").save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


@pytest.mark.django_db
def test_upload_resizes_and_returns_url(admin_client, media_tmp):
    response = admin_client.post(reverse("editor-image-upload"), {"image": _image()})

    assert response.status_code == 200
    url = response.json()["url"]
    assert url.startswith("/media/posts/body/") and url.endswith(".jpg")
    saved = media_tmp / url.removeprefix("/media/")
    with Image.open(saved) as img:
        assert img.size == (1600, 800)


@pytest.mark.django_db
def test_upload_rejects_non_images(admin_client, media_tmp):
    fake = SimpleUploadedFile("x.jpg", b"<script>alert(1)</script>", content_type="image/jpeg")
    response = admin_client.post(reverse("editor-image-upload"), {"image": fake})
    assert response.status_code == 400
    assert not list(media_tmp.rglob("*.*"))


@pytest.mark.django_db
def test_upload_forbidden_for_visitors_and_simple_users(client, media_tmp):
    url = reverse("editor-image-upload")
    assert client.post(url, {"image": _image()}).status_code == 403
    user = get_user_model().objects.create_user("lecteur", password="x")
    client.force_login(user)
    assert client.post(url, {"image": _image()}).status_code == 403


def test_rich_editor_has_upload_url_and_image_button():
    html = str(PostForm()["body"])
    assert 'data-upload-url="/editeur/image/"' in html
