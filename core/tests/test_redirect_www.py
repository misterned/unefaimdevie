import pytest


@pytest.mark.django_db
def test_www_redirige_vers_le_domaine_principal(client):
    reponse = client.get("/posts/?groupe=mer", HTTP_HOST="www.unefaimdevie.fr")
    assert reponse.status_code == 301
    assert reponse["Location"] == "https://unefaimdevie.fr/posts/?groupe=mer"


@pytest.mark.django_db
def test_domaine_principal_non_redirige(client):
    assert client.get("/posts/", HTTP_HOST="unefaimdevie.fr").status_code == 200
