"""
Envoi de la newsletter hebdomadaire.

    python manage.py envoyer_newsletter               # si le créneau de la semaine est passé
    python manage.py envoyer_newsletter --maintenant  # tout de suite, articles en attente

Lancée toutes les heures par deploy/azure/startup.sh (voir core/newsletter.py).
"""
from django.core.management.base import BaseCommand

from core.newsletter import envoyer_newsletter


class Command(BaseCommand):
    help = "Envoie le récapitulatif hebdomadaire des nouveaux articles aux abonnés."

    def add_arguments(self, parser):
        parser.add_argument("--maintenant", action="store_true",
                            help="Envoyer sans attendre le créneau de la semaine.")

    def handle(self, *args, **options):
        self.stdout.write(envoyer_newsletter(forcer=options["maintenant"]))
