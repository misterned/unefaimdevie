import pytest


@pytest.fixture(autouse=True)
def _plain_static_storage(settings):
    """Les tests n'ont pas besoin du manifeste généré par collectstatic."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }


@pytest.fixture(autouse=True)
def _pas_de_redirection_https(settings):
    """En CI (DEBUG=False), le client de test parle en HTTP : pas de redirection HTTPS."""
    settings.SECURE_SSL_REDIRECT = False
