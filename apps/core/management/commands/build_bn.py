from django.core.management.base import BaseCommand

from apps.core.i18n import build


class Command(BaseCommand):
    help = "Build the Bangla translation files from locale/bn.txt and locale/bn_extra.txt."

    def handle(self, *args, **options):
        count, target = build()
        self.stdout.write(self.style.SUCCESS(f"Wrote {count} Bangla strings to {target}"))
        self.stdout.write("Restart the server to load the new translations.")
