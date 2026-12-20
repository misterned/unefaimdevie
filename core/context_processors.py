from django.conf import settings

from .models import Lieu, Rubrique
from .services import user_is_animateur


def role_flags(request):
    user = request.user
    return {
        "is_animateur": user_is_animateur(user),
        "nav_rubriques": Rubrique.objects.filter(dans_menu=True),
        # Le lien « Carte » n'apparaît qu'une fois un premier lieu rendu visible.
        "nav_carte": Lieu.objects.filter(publie=True).exists(),
        "appinsights_connection_string": getattr(
            settings, "APPLICATIONINSIGHTS_CONNECTION_STRING", ""
        ),
    }
