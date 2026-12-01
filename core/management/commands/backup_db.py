"""
Sauvegarde de la base SQLite vers un conteneur Azure Blob PRIVÉ (ou un dossier local).

    python manage.py backup_db                 # vers Azure (conteneur AZURE_BACKUP_CONTAINER)
    python manage.py backup_db --local backups # vers un dossier local
    python manage.py backup_db --keep 30       # nombre de sauvegardes conservées (défaut 30)

Restauration : télécharger le fichier .sqlite3.gz depuis le portail Azure, le décompresser
et le placer à la place de /home/site/wwwroot/db.sqlite3 (application arrêtée).
"""
import gzip
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.utils import timezone

PREFIX = "db/"


def _container_client():
    from azure.storage.blob import BlobServiceClient

    container = os.environ.get("AZURE_BACKUP_CONTAINER", "backups").strip() or "backups"
    conn = os.environ.get("AZURE_STORAGE_CONNECTION_STRING", "").strip()
    if conn:
        service = BlobServiceClient.from_connection_string(conn)
    else:
        account = (
            os.environ.get("AZURE_STORAGE_ACCOUNT_NAME", "")
            or os.environ.get("AZURE_ACCOUNT_NAME", "")  # ancien nom, comme settings.py
        ).strip()
        key = os.environ.get("AZURE_STORAGE_ACCOUNT_KEY", "").strip()
        if not (account and key):
            raise CommandError("Identifiants Azure Storage absents (connection string ou clé).")
        service = BlobServiceClient(f"https://{account}.blob.core.windows.net", credential=key)
    client = service.get_container_client(container)
    if not client.exists():
        client.create_container()  # privé par défaut : aucun accès public
    return client


class Command(BaseCommand):
    help = "Sauvegarde la base SQLite (compressée) vers Azure Blob privé ou un dossier local."

    def add_arguments(self, parser):
        parser.add_argument("--local", help="Dossier local de destination (au lieu d'Azure).")
        parser.add_argument("--keep", type=int, default=30, help="Sauvegardes conservées.")

    def handle(self, *args, **options):
        db = settings.DATABASES["default"]
        if db["ENGINE"] != "django.db.backends.sqlite3":
            self.stdout.write("Base non SQLite : sauvegarde ignorée (gérée par le fournisseur).")
            return

        name = f"db-{timezone.now():%Y-%m-%d_%H%M}.sqlite3.gz"
        with tempfile.TemporaryDirectory() as tmp:
            snapshot = Path(tmp) / "snapshot.sqlite3"
            # API de sauvegarde SQLite : copie cohérente même si le site écrit en même temps.
            src = sqlite3.connect(str(db["NAME"]))
            dst = sqlite3.connect(str(snapshot))
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()
            archive = Path(tmp) / name
            with open(snapshot, "rb") as f_in, gzip.open(archive, "wb") as f_out:
                shutil.copyfileobj(f_in, f_out)

            if options["local"]:
                self._save_local(archive, Path(options["local"]), options["keep"])
            else:
                self._save_azure(archive, options["keep"])
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde créée : {name}"))

    def _save_local(self, archive, folder, keep):
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archive, folder / archive.name)
        old = sorted(folder.glob("db-*.sqlite3.gz"))[:-keep] if keep > 0 else []
        for path in old:
            path.unlink()

    def _save_azure(self, archive, keep):
        client = _container_client()
        with open(archive, "rb") as data:
            client.upload_blob(PREFIX + archive.name, data, overwrite=True)
        names = sorted(b.name for b in client.list_blobs(name_starts_with=PREFIX))
        for blob_name in names[:-keep] if keep > 0 else []:
            client.delete_blob(blob_name)
