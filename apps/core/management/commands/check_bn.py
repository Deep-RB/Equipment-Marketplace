from django.core.management.base import BaseCommand, CommandError

from apps.core.i18n_check import missing_translations


class Command(BaseCommand):
    help = "List interface strings that have no Bangla translation in locale/bn.txt or bn_extra.txt."

    def handle(self, *args, **options):
        missing = missing_translations()
        if not missing:
            self.stdout.write(self.style.SUCCESS("Every interface string has a Bangla translation."))
            return
        for text in missing:
            self.stdout.write(text)
        raise CommandError(f"{len(missing)} strings need a line in locale/bn_extra.txt")
