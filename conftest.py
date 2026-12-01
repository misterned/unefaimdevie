import pytest


@pytest.fixture(autouse=True)
def _plain_static_storage(settings):
    """Les tests n'ont pas besoin du manifeste généré par collectstatic."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
