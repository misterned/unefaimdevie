"""Importe un export CSV d'Application Insights : python manage.py importer_lectures fichier.csv"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core.lectures import importer_csv


class Command(BaseCommand):
    help = "Importe les lectures d'articles exportées d'Azure Application Insights (CSV)."

    def add_arguments(self, parser):
        parser.add_argument("fichier")

    def handle(self, *args, **options):
        chemin = Path(options["fichier"])
        if not chemin.exists():
            raise CommandError(f"Fichier introuvable : {chemin}")
        importees, ignorees = importer_csv(chemin.read_bytes())
        self.stdout.write(f"{importees} ligne(s) importée(s), {ignorees} ignorée(s).")
