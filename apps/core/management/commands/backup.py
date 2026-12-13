"""manage.py backup: one zip with everything needed to rebuild the site.

  db.sqlite3   the database, copied while the site keeps running (SQLite), or
  data.json    every row as Django fixtures (PostgreSQL / MySQL; pg_dump is the faster option there)
  private/     company verification documents and dispute evidence (PRIVATE_MEDIA_ROOT)
  media/       uploaded machine photos (MEDIA_ROOT)
  backup.json  when, which database, and the newest migration of every app

Archives go to BACKUP_DIR (default backups/) as makron-YYYYMMDD-HHMMSS.zip; the newest BACKUP_KEEP
(default 14) are kept. Run it daily from cron or the Task Scheduler and copy the folder off the server.
How to restore: docs/DEPLOY.md."""
import json
import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path

import django
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.utils import timezone

PREFIX = "makron-"


def database_vendor():
    return connection.vendor


class Command(BaseCommand):
    help = "Back up the database, company documents and uploaded photos into one zip."

    def add_arguments(self, parser):
        parser.add_argument("--output", help="Folder for the archive (default: BACKUP_DIR).")
        parser.add_argument("--keep", type=int, help="How many archives to keep (default: BACKUP_KEEP; 0 = all).")

    def handle(self, *args, **options):
        folder = Path(options["output"] or settings.BACKUP_DIR)
        keep = settings.BACKUP_KEEP if options["keep"] is None else options["keep"]
        folder.mkdir(parents=True, exist_ok=True)
        stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
        target = folder / f"{PREFIX}{stamp}.zip"
        partial = target.with_suffix(".zip.part")
        with tempfile.TemporaryDirectory() as scratch:
            database = self._database(Path(scratch))
            try:
                with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
                    archive.write(database, database.name)
                    files = {"private": self._add_folder(archive, settings.PRIVATE_MEDIA_ROOT, "private"),
                             "media": self._add_folder(archive, settings.MEDIA_ROOT, "media")}
                    archive.writestr("backup.json", json.dumps(self._manifest(database.name, files), indent=2))
            except BaseException:
                partial.unlink(missing_ok=True)
                raise
        os.replace(partial, target)       # a half-written archive never looks like a backup
        removed = self._prune(folder, keep)
        size = target.stat().st_size / (1024 * 1024)
        self.stdout.write(self.style.SUCCESS(f"Backup written: {target} ({size:.1f} MB)"))
        if removed:
            self.stdout.write(f"Removed {removed} older backup(s); keeping {keep}.")
        return None

    def _database(self, scratch):
        if database_vendor() == "sqlite":
            if connection.in_atomic_block:
                # SQLite's backup would wait forever for this connection's own write lock.
                raise CommandError("Run the backup outside a database transaction.")
            copy = scratch / "db.sqlite3"
            connection.ensure_connection()
            destination = sqlite3.connect(copy)
            try:
                connection.connection.backup(destination)   # consistent even while others write
            finally:
                destination.close()
            return copy
        dump = scratch / "data.json"
        # Our own UTF-8 file: dumpdata's --output uses the system encoding, which can't hold Bangla on Windows.
        with dump.open("w", encoding="utf-8") as stream:
            call_command("dumpdata", natural_foreign=True, natural_primary=True, indent=None, stdout=stream,
                         exclude=["contenttypes", "auth.permission", "sessions"], verbosity=0)
        return dump

    def _add_folder(self, archive, root, name):
        root = Path(root)
        count = 0
        if not root.is_dir():
            return count
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(path, f"{name}/{path.relative_to(root).as_posix()}")
                count += 1
        return count

    def _manifest(self, database_file, files):
        latest = {}
        for app, name in MigrationRecorder(connection).migration_qs.order_by("app", "name").values_list("app", "name"):
            latest[app] = name
        return {"created": timezone.localtime().isoformat(timespec="seconds"), "django": django.get_version(),
                "database": {"vendor": database_vendor(), "file": database_file}, "files": files,
                "migrations": latest}

    def _prune(self, folder, keep):
        if keep < 1:
            return 0
        archives = sorted(folder.glob(f"{PREFIX}*.zip"), key=lambda p: p.name, reverse=True)
        for old in archives[keep:]:
            old.unlink()
        return len(archives[keep:])
