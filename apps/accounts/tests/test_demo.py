import shutil
import tempfile
from io import StringIO

from django.core.checks import run_checks
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.demo import DEMO_ACCOUNTS
from apps.accounts.models import User

TEMP = tempfile.mkdtemp(prefix="makron-test-")


@override_settings(PRIVATE_MEDIA_ROOT=TEMP, MEDIA_ROOT=TEMP)
class DemoModeTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP, ignore_errors=True)

    def setUp(self):
        call_command("seed_demo", stdout=StringIO())

    def test_seed_demo_creates_three_passwordless_demo_accounts_and_is_repeatable(self):
        call_command("seed_demo", stdout=StringIO())
        demo = User.objects.filter(email__in=[email for email, *_ in DEMO_ACCOUNTS.values()], is_demo=True)
        self.assertEqual(sorted(demo.values_list("role", flat=True)), ["admin", "provider", "renter"])
        self.assertTrue(all(not u.has_usable_password() and u.email_verified for u in demo))

    @override_settings(DEMO_MODE=False)
    def test_demo_login_does_not_exist_when_demo_mode_is_off(self):
        self.assertEqual(self.client.post(reverse("accounts:demo_login"), {"role": "admin"}).status_code, 404)
        self.assertNotContains(self.client.get(reverse("accounts:login")), "One-tap demo access")

    @override_settings(DEMO_MODE=True)
    def test_one_tap_login_and_role_switch(self):
        self.assertContains(self.client.get(reverse("accounts:login")), "One-tap demo access")
        response = self.client.post(reverse("accounts:demo_login"), {"role": "admin"})
        self.assertRedirects(response, "/admin/overview/")
        page = self.client.get("/admin/overview/")
        self.assertContains(page, "Demo mode")
        self.assertContains(page, 'aria-pressed="true"')
        self.assertRedirects(self.client.post(reverse("accounts:demo_login"), {"role": "provider"}), "/owner/overview/")

    @override_settings(DEMO_MODE=True)
    def test_demo_accounts_cannot_reset_or_change_password(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "bengal@makron.demo"})
        from django.core import mail
        self.assertEqual(len(mail.outbox), 0)
        self.client.post(reverse("accounts:demo_login"), {"role": "provider"})
        self.assertContains(self.client.get("/owner/settings/"), "Demo accounts have no password.")

    @override_settings(DEMO_MODE=True, DEBUG=False)
    def test_warning_when_demo_mode_is_on_in_production(self):
        self.assertIn("accounts.W001", [m.id for m in run_checks()])
