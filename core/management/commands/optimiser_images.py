"""Allège une fois pour toutes les images de couverture déjà en ligne (articles, publicités)."""
from django.core.management.base import BaseCommand

from core.images import est_optimisee, optimiser_champ
from core.models import Advertisement, Post


def _taille(fichier):
    try:
        return fichier.storage.size(fichier.name)
    except Exception:
        return 0


class Command(BaseCommand):
    help = "Crée une version JPEG allégée (1600 px) des images de couverture ; garde les originaux."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Lister sans rien modifier.")

    def handle(self, *args, dry_run=False, **options):
        avant = apres = traitees = 0
        for modele in (Post, Advertisement):
            for objet in modele.objects.exclude(image="").exclude(image__isnull=True):
                if est_optimisee(objet.image.name):
                    continue
                taille = _taille(objet.image)
                if dry_run:
                    self.stdout.write(f"{modele.__name__} {objet.pk} : {objet.image.name} "
                                      f"({taille / 1024:.0f} Ko)")
                    continue
                nouveau = optimiser_champ(objet)
                if not nouveau:
                    self.stdout.write(f"  inchangée : {objet.image.name}")
                    continue
                nouvelle_taille = _taille(objet.image)
                avant += taille
                apres += nouvelle_taille
                traitees += 1
                self.stdout.write(f"{modele.__name__} {objet.pk} : {taille / 1024:.0f} Ko → "
                                  f"{nouvelle_taille / 1024:.0f} Ko ({nouveau})")
        if not dry_run:
            self.stdout.write(self.style.SUCCESS(
                f"{traitees} image(s) allégée(s) : {avant / 1048576:.1f} Mo → "
                f"{apres / 1048576:.1f} Mo. Les originaux sont conservés."))
