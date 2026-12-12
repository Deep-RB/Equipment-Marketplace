import gettext
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from apps.core.i18n import read_pairs
from apps.core.i18n_check import missing_translations


class BanglaCatalogTests(SimpleTestCase):
    def test_every_interface_string_has_bangla(self):
        missing = missing_translations()
        self.assertEqual(missing, [], "Add these to locale/bn_extra.txt, then run manage.py build_bn")

    def test_compiled_catalog_matches_sources(self):
        """Fails when bn.txt / bn_extra.txt changed but `manage.py build_bn` was not run."""
        mo = Path(settings.LOCALE_PATHS[0]) / "bn" / "LC_MESSAGES" / "django.mo"
        with mo.open("rb") as fh:
            compiled = gettext.GNUTranslations(fh)
        pairs = read_pairs()
        stale = [k for k, v in pairs.items() if compiled.gettext(k) != v]
        self.assertEqual(stale, [], "Run: python manage.py build_bn")
        self.assertEqual(compiled.info().get("content-type"), "text/plain; charset=UTF-8")
