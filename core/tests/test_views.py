import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from core.models import Post


@pytest.mark.django_db
def test_home_view_status_code():
    client = Client()
    url = reverse("home")
    response = client.get(url)
    assert response.status_code == 200

@pytest.mark.django_db
def test_post_list_view_status_code():
    client = Client()
    url = reverse("post-list")
    response = client.get(url)
    assert response.status_code == 200
