"""The commands a deploy runs: build_bn / check_bn (Bangla catalog), backup on PostgreSQL or
MySQL, and the SMS switch."""
import gettext
import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.accounts import sms
from apps.accounts.tests.helpers import make_user


class BuildBanglaTests(TestCase):
    def setUp(self):
        self.locale = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.locale, ignore_errors=True)
        (self.locale / "bn.txt").write_text(
            "# the prototype's lines\nHome|হোম\nSave|সংরক্ষণ\nUp to 100%|১০০% পর্যন্ত\n", encoding="utf-8")
        (self.locale / "bn_extra.txt").write_text(
            '\n# Phase N\nSave|সেভ করুন\nSay "hi"|"হাই" বলুন\nWithdraw %(code)s?|%(code)s প্রত্যাহার করবেন?\n',
            encoding="utf-8")

    def build(self):
        out = io.StringIO()
        with override_settings(LOCALE_PATHS=[self.locale]):
            call_command("build_bn", stdout=out)
        mo = self.locale / "bn" / "LC_MESSAGES" / "django.mo"
        with mo.open("rb") as handle:
            return gettext.GNUTranslations(handle), out.getvalue()

    def test_builds_a_catalog_python_can_read(self):
        catalog, output = self.build()
        self.assertIn("Restart the server", output)
        self.assertEqual(catalog.gettext("Home"), "হোম")
        self.assertEqual(catalog.gettext("Save"), "সেভ করুন")              # a later line wins
        self.assertEqual(catalog.gettext('Say "hi"'), '"হাই" বলুন')
        self.assertEqual(catalog.gettext("Up to 100%%"), "১০০%% পর্যন্ত")   # the key {% translate %} asks for
        self.assertEqual(catalog.gettext("Withdraw %(code)s?"), "%(code)s প্রত্যাহার করবেন?")
        self.assertEqual(catalog.gettext("Not in the files"), "Not in the files")
        po = (self.locale / "bn" / "LC_MESSAGES" / "django.po").read_text(encoding="utf-8")
        self.assertIn('msgid "Say \\"hi\\""', po)

    def test_a_line_without_a_bar_is_reported_with_its_place(self):
        (self.locale / "bn_extra.txt").write_text("Home|হোম\nbroken line\n", encoding="utf-8")
        with override_settings(LOCALE_PATHS=[self.locale]), self.assertRaisesMessage(ValueError, "bn_extra.txt:2"):
            call_command("build_bn", stdout=io.StringIO())


class CheckBanglaTests(TestCase):
    def test_the_real_catalog_is_complete(self):
        out = io.StringIO()
        call_command("check_bn", stdout=out)
        self.assertIn("Every interface string has a Bangla translation", out.getvalue())

    def test_missing_strings_are_listed_and_fail(self):
        out = io.StringIO()
        with mock.patch("apps.core.management.commands.check_bn.missing_translations",
                        return_value=["New button"]):
            with self.assertRaisesMessage(CommandError, "1 strings need a line"):
                call_command("check_bn", stdout=out)
        self.assertIn("New button", out.getvalue())


class BackupOtherDatabaseTests(TestCase):
    def test_postgresql_or_mysql_are_saved_as_fixtures(self):
        make_user(email="fixture@example.com", name="রহিম উদ্দিন")
        out_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, out_dir, ignore_errors=True)
        from apps.core.management.commands import backup
        with mock.patch.object(backup, "database_vendor", return_value="postgresql"), \
                override_settings(PRIVATE_MEDIA_ROOT=out_dir / "none", MEDIA_ROOT=out_dir / "none"):
            call_command("backup", output=str(out_dir), stdout=io.StringIO())
        archive = next(out_dir.glob("makron-*.zip"))
        with zipfile.ZipFile(archive) as z:
            self.assertNotIn("db.sqlite3", z.namelist())
            rows = json.loads(z.read("data.json"))
            manifest = json.loads(z.read("backup.json"))
        users = {row["fields"].get("email"): row["fields"] for row in rows if row["model"] == "accounts.user"}
        self.assertEqual(users["fixture@example.com"]["name"], "রহিম উদ্দিন")
        self.assertNotIn("contenttypes.contenttype", {row["model"] for row in rows})
        self.assertEqual(manifest["database"], {"vendor": "postgresql", "file": "data.json"})


class SmsTests(TestCase):
    def test_off_by_default_outside_development(self):
        with override_settings(SMS_BACKEND=""):
            self.assertFalse(sms.sms_enabled())
            with self.assertRaises(sms.SMSUnavailable):
                sms.send_sms("+8801712345678", "Your code is 123456")

    def test_console_writes_the_message_to_the_log(self):
        with override_settings(SMS_BACKEND="console"), self.assertLogs("makron.sms", "WARNING") as logs:
            self.assertTrue(sms.sms_enabled())
            sms.send_sms("+8801712345678", "Your code is 123456")
        self.assertIn("Your code is 123456", logs.output[0])
