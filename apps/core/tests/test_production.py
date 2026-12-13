"""Phase 11: what a live site needs: security headers, rate limits behind a proxy, error pages,
health check, robots.txt and sitemap, the deploy checks and backups."""
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core import mail
from django.core.management import call_command
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from apps.accounts import views as account_views
from apps.accounts.tests.helpers import make_user
from apps.assistant import views as assistant_views
from apps.companies.models import Company
from apps.core import checks, ratelimit
from apps.core.middleware import policy_header
from apps.core.storage import StaticStorage
from apps.machines.models import Machine
from apps.machines.tests.helpers import machine, provider

TEMPLATES = Path(settings.BASE_DIR, "templates")


class SecurityHeaderTests(TestCase):
    def test_pages_carry_csp_and_permissions_policy(self):
        response = self.client.get(reverse("core:home"))
        csp = response["Content-Security-Policy"]
        self.assertIn("script-src 'self' https://cdnjs.cloudflare.com", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("unsafe-inline", csp.split("script-src")[1].split(";")[0])
        self.assertIn("camera=()", response["Permissions-Policy"])
        self.assertEqual(response["X-Frame-Options"], "DENY")

    def test_report_only_switch(self):
        with override_settings(CSP_REPORT_ONLY=True):
            response = Client().get(reverse("core:home"))
        self.assertIn("Content-Security-Policy-Report-Only", response)
        self.assertNotIn("Content-Security-Policy", response)

    def test_a_view_with_its_own_policy_keeps_it(self):
        from django.http import HttpResponse
        from apps.core.middleware import SecurityHeadersMiddleware

        def view(request):
            response = HttpResponse("file")
            response["Content-Security-Policy"] = "sandbox"
            return response
        response = SecurityHeadersMiddleware(view)(RequestFactory().get("/"))
        self.assertEqual(response["Content-Security-Policy"], "sandbox")

    def test_policy_header_format(self):
        self.assertEqual(policy_header({"a": ["x", "y"], "b": ["z"]}), "a x y; b z")

    def test_no_template_has_inline_script_or_event_handler(self):
        # The policy forbids inline scripts: code lives in static/js, data in json_script / type=application/json.
        for path in TEMPLATES.rglob("*.html"):
            text = path.read_text(encoding="utf-8")
            for tag in re.findall(r"<script\b[^>]*>", text):
                with self.subTest(template=str(path), tag=tag):
                    self.assertTrue("src=" in tag or "application/json" in tag, tag)
            with self.subTest(template=str(path)):
                self.assertNotRegex(text, r"\son[a-z]+\s*=\s*[\"']")

    def test_rendered_pages_have_no_inline_script(self):
        for url in (reverse("core:home"), reverse("core:explore"), reverse("accounts:login")):
            html = self.client.get(url).content.decode()
            for tag in re.findall(r"<script\b[^>]*>", html):
                with self.subTest(url=url, tag=tag):
                    self.assertTrue("src=" in tag or "application/json" in tag, tag)

    def test_csrf_cookie_is_not_readable_by_scripts(self):
        self.assertTrue(settings.CSRF_COOKIE_HTTPONLY)


class ClientAddressTests(TestCase):
    def request(self, forwarded=None, remote="10.0.0.1"):
        meta = {"REMOTE_ADDR": remote}
        if forwarded is not None:
            meta["HTTP_X_FORWARDED_FOR"] = forwarded
        return RequestFactory().get("/", **meta)

    def test_without_proxies_the_header_is_ignored(self):
        with override_settings(TRUSTED_PROXIES=0):
            self.assertEqual(ratelimit.client_ip(self.request("6.6.6.6")), "10.0.0.1")

    def test_behind_one_proxy_the_last_address_counts(self):
        with override_settings(TRUSTED_PROXIES=1):
            self.assertEqual(ratelimit.client_ip(self.request("203.0.113.9")), "203.0.113.9")
            # A visitor's own made-up header is in front of what nginx appends.
            self.assertEqual(ratelimit.client_ip(self.request("6.6.6.6, 203.0.113.9")), "203.0.113.9")
            self.assertEqual(ratelimit.client_ip(self.request()), "10.0.0.1")

    def test_behind_two_proxies(self):
        with override_settings(TRUSTED_PROXIES=2):
            self.assertEqual(ratelimit.client_ip(self.request("6.6.6.6, 203.0.113.9, 10.0.0.5")), "203.0.113.9")
            self.assertEqual(ratelimit.client_ip(self.request("203.0.113.9")), "10.0.0.1")   # too short: not trusted

    def test_login_throttle_uses_the_real_address(self):
        from apps.accounts.throttle import client_ip
        with override_settings(TRUSTED_PROXIES=1):
            self.assertEqual(client_ip(self.request("198.51.100.7")), "198.51.100.7")


class RateLimitTests(TestCase):
    def test_hit_counts_per_key_and_scope(self):
        self.assertFalse(ratelimit.hit("t", "a", 2, 60))
        self.assertFalse(ratelimit.hit("t", "a", 2, 60))
        self.assertTrue(ratelimit.hit("t", "a", 2, 60))
        self.assertFalse(ratelimit.hit("t", "b", 2, 60))
        self.assertFalse(ratelimit.hit("other", "a", 2, 60))
        self.assertEqual(ratelimit.count("t", "A"), 3)       # keys ignore case

    def test_sign_ups_from_one_address_are_capped(self):
        data = {"role": "renter", "name": "Karim", "phone": "+880 1712-345678", "password": "Strong-pass-2026"}
        with mock.patch.object(account_views, "SIGNUPS_PER_HOUR", 1):
            first = self.client.post(reverse("accounts:register"), {**data, "email": "one@example.com"})
            self.assertRedirects(first, reverse("accounts:verify"), fetch_redirect_response=False)
            Client().post(reverse("accounts:logout"))
            second = Client().post(reverse("accounts:register"), {**data, "email": "two@example.com"})
        self.assertEqual(second.status_code, 200)
        self.assertContains(second, "Too many new accounts from your network")
        self.assertFalse(Company.objects.filter(user__email="two@example.com").exists())
        from apps.accounts.models import User
        self.assertFalse(User.objects.filter(email="two@example.com").exists())

    def test_password_reset_emails_are_capped_without_saying_so(self):
        make_user(email="owner@example.com")
        done = reverse("accounts:password_reset_done")
        with mock.patch.object(account_views, "RESETS_PER_HOUR", (10, 2)):
            for _ in range(3):
                response = self.client.post(reverse("accounts:password_reset"), {"email": "owner@example.com"})
                self.assertRedirects(response, done)
        self.assertEqual(len(mail.outbox), 2)

    def test_assistant_answers_429_past_the_limit(self):
        url = reverse("assistant:chat")
        body = json.dumps({"message": "hello"})
        with mock.patch.object(assistant_views, "MESSAGES_PER_MINUTE", 2):
            codes = [self.client.post(url, body, content_type="application/json").status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])


class ErrorPageTests(TestCase):
    def test_403_400_and_404_pages(self):
        from apps.core import views
        request = RequestFactory().get("/")
        request.user = make_user(email="someone@example.com")
        response = views.permission_denied(request)
        self.assertEqual(response.status_code, 403)
        self.assertIn("You can't open this page", response.content.decode())
        self.assertEqual(views.bad_request(RequestFactory().get("/")).status_code, 400)
        self.assertEqual(self.client.get("/no-such-page/").status_code, 404)

    def test_500_page_needs_no_database_or_context(self):
        from django.template.loader import get_template
        html = get_template("500.html").render({})
        self.assertIn("Something went wrong", html)
        self.assertNotIn("{%", html)

    def test_expired_form_gets_a_friendly_page_with_a_safe_way_back(self):
        strict = Client(enforce_csrf_checks=True)
        response = strict.post(reverse("accounts:login"), {"email": "a@b.c", "password": "x"},
                               HTTP_REFERER="http://testserver/login/")
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "This form has expired", status_code=403)
        self.assertContains(response, 'href="http://testserver/login/"', status_code=403)
        elsewhere = strict.post(reverse("accounts:login"), {}, HTTP_REFERER="https://evil.example/")
        self.assertNotContains(elsewhere, "evil.example", status_code=403)


class HealthAndCrawlerTests(TestCase):
    def test_health_reports_database_and_cache(self):
        response = self.client.get(reverse("core:health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok", "cache": "ok"})
        self.assertIn("no-cache", response["Cache-Control"])

    def test_health_is_503_when_the_database_fails(self):
        with mock.patch("apps.core.views.connection.cursor", side_effect=Exception("down")):
            response = self.client.get(reverse("core:health"))
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["database"], "error")

    def test_robots_txt(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")
        text = response.content.decode()
        for path in ("/admin/", "/owner/", "/sme/", "/documents/", "/disputes/"):
            self.assertIn(f"Disallow: {path}\n", text)
        self.assertIn("Sitemap: http://testserver/sitemap.xml", text)
        self.assertNotIn("Disallow: /machines/\n", text)

    def test_sitemap_lists_public_pages_and_listed_machines_only(self):
        company = provider()
        listed = machine(company, name="Listed Lathe")
        hidden = machine(company, name="Pending Press", status=Machine.Status.PENDING)
        xml = self.client.get("/sitemap.xml").content.decode()
        self.assertIn(f"http://testserver{listed.get_absolute_url()}", xml)
        self.assertNotIn(hidden.get_absolute_url(), xml)
        self.assertIn("http://testserver/explore/", xml)
        self.assertIn("http://testserver/impact/", xml)

    def test_favicon_points_to_the_icon(self):
        response = self.client.get("/favicon.ico")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].endswith("img/icon-192.png"))


class DeployCheckTests(TestCase):
    def ids(self):
        return {message.id for message in checks.production_settings(None)}

    def test_a_laptop_setup_is_flagged(self):
        with override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
                               EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend", HTTPS_ONLY=False,
                               SMS_BACKEND="console", CONTACT_EMAIL="support@makron.demo", ADMINS=[]):
            self.assertEqual(self.ids(), {"makron.W001", "makron.W002", "makron.W003", "makron.W004",
                                          "makron.W005", "makron.W006"})

    def test_a_production_setup_passes(self):
        with override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache",
                                                   "LOCATION": "makron_cache"}},
                               EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend", HTTPS_ONLY=True,
                               SMS_BACKEND="", CONTACT_EMAIL="support@makron.com.bd",
                               ADMINS=[("Ops", "ops@makron.com.bd")]):
            self.assertEqual(self.ids(), set())

    def test_private_documents_inside_a_public_folder_is_an_error(self):
        with override_settings(PRIVATE_MEDIA_ROOT=Path(settings.MEDIA_ROOT) / "private"):
            self.assertIn("makron.E001", self.ids())

    def test_missing_static_file_does_not_break_a_page(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        (root / "img").mkdir()
        (root / "img" / "real.png").write_bytes(b"png")
        storage = StaticStorage(location=root, base_url="/static/")
        with self.assertLogs("makron.static", "WARNING"):
            self.assertEqual(storage.url("img/gone.png"), "/static/img/gone.png")
        self.assertRegex(storage.url("img/real.png"), r"^/static/img/real\.[0-9a-f]{12}\.png$")

    def test_backup_refuses_to_run_inside_a_transaction(self):
        from django.core.management.base import CommandError
        with self.assertRaisesMessage(CommandError, "outside a database transaction"):
            call_command("backup", output=tempfile.mkdtemp(), stdout=io.StringIO())


class BackupTests(TransactionTestCase):
    # Not TestCase: the backup reads the database the way the live site does, with no transaction open.
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "private" / "documents").mkdir(parents=True)
        (self.root / "private" / "documents" / "licence.pdf").write_bytes(b"%PDF-1.4 test")
        (self.root / "media" / "machines").mkdir(parents=True)
        (self.root / "media" / "machines" / "photo.jpg").write_bytes(b"\xff\xd8\xff test")
        self.out = self.root / "backups"

    def backup(self, **options):
        with override_settings(PRIVATE_MEDIA_ROOT=self.root / "private", MEDIA_ROOT=self.root / "media"):
            call_command("backup", output=str(self.out), stdout=io.StringIO(), **options)
        return sorted(self.out.glob("makron-*.zip"))

    def test_archive_holds_database_documents_and_photos(self):
        make_user(email="kept@example.com")
        archive = self.backup()[-1]
        with zipfile.ZipFile(archive) as z:
            names = set(z.namelist())
            self.assertIn("private/documents/licence.pdf", names)
            self.assertIn("media/machines/photo.jpg", names)
            manifest = json.loads(z.read("backup.json"))
            z.extract("db.sqlite3", self.root / "restore")
        self.assertEqual(manifest["files"], {"private": 1, "media": 1})
        self.assertEqual(manifest["database"]["vendor"], "sqlite")
        self.assertIn("accounts", manifest["migrations"])
        db = sqlite3.connect(self.root / "restore" / "db.sqlite3")
        try:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            emails = {row[0] for row in db.execute("SELECT email FROM accounts_user")}
        finally:
            db.close()
        self.assertIn("kept@example.com", emails)
        self.assertFalse(list(self.out.glob("*.part")))

    def test_only_the_newest_archives_are_kept(self):
        self.out.mkdir()
        for stamp in ("20250101-000000", "20250102-000000", "20250103-000000"):
            (self.out / f"makron-{stamp}.zip").write_bytes(b"old")
        (self.out / "notes.txt").write_text("not a backup")
        kept = self.backup(keep=2)
        self.assertEqual(len(kept), 2)
        self.assertEqual(kept[0].name, "makron-20250103-000000.zip")
        self.assertTrue((self.out / "notes.txt").exists())


PRODUCTION = {"DEBUG": "0", "ALLOWED_HOSTS": "makron.example", "CSRF_TRUSTED_ORIGINS": "https://makron.example",
              "HTTPS_ONLY": "1", "TRUSTED_PROXIES": "1", "EMAIL_HOST": "smtp.example.com", "SMS_BACKEND": "",
              "DEMO_MODE": "0", "CONTACT_EMAIL": "support@makron.example", "ADMINS": "Ops <ops@makron.example>",
              "CACHE_BACKEND": "", "EMAIL_BACKEND": ""}
SHOW_SETTINGS = """import json
from django.conf import settings as s
print(json.dumps({"static": s.STORAGES["staticfiles"]["BACKEND"], "cache": s.CACHES["default"]["BACKEND"],
    "ssl_redirect": s.SECURE_SSL_REDIRECT, "proxy": s.SECURE_PROXY_SSL_HEADER, "hsts": s.SECURE_HSTS_SECONDS,
    "cookies": [s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.LANGUAGE_COOKIE_SECURE],
    "email": s.EMAIL_BACKEND, "sms": s.SMS_BACKEND, "admins": s.ADMINS, "debug": s.DEBUG}))"""


class ProductionSettingsTests(TestCase):
    """Loads the settings the way a live server does, in a separate process (DEBUG off, HTTPS on)."""

    def manage(self, *args, **env):
        environment = {key: value for key, value in os.environ.items() if key not in PRODUCTION}
        environment.update(PRODUCTION, SECRET_KEY=secrets.token_urlsafe(50), PYTHONIOENCODING="utf-8")
        environment.update(env)
        return subprocess.run([sys.executable, "manage.py", *args], cwd=settings.BASE_DIR, env=environment,
                              capture_output=True, text=True, encoding="utf-8", timeout=120)

    def test_a_correct_production_setup_passes_the_deploy_check(self):
        result = self.manage("check", "--deploy")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = result.stdout + result.stderr
        # Left on purpose: HSTS for subdomains and the preload list are hard to undo (docs/DEPLOY.md).
        found = set(re.findall(r"\((\w+\.\w\d+)\)", output))
        self.assertEqual(found, {"security.W005", "security.W021"}, output)

    def test_production_values(self):
        result = self.manage("shell", "-c", SHOW_SETTINGS)
        self.assertEqual(result.returncode, 0, result.stderr)
        values = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(values["static"], "apps.core.storage.StaticStorage")
        self.assertEqual(values["cache"], "django.core.cache.backends.db.DatabaseCache")
        self.assertTrue(values["ssl_redirect"])
        self.assertEqual(values["proxy"], ["HTTP_X_FORWARDED_PROTO", "https"])
        self.assertEqual(values["hsts"], 30 * 24 * 3600)
        self.assertEqual(values["cookies"], [True, True, True])
        self.assertEqual(values["email"], "django.core.mail.backends.smtp.EmailBackend")
        self.assertEqual(values["sms"], "")
        self.assertEqual(values["admins"], [["Ops", "ops@makron.example"]])
        self.assertFalse(values["debug"])

    def test_blank_values_from_the_example_file_mean_the_default(self):
        result = self.manage("shell", "-c", "from django.conf import settings as s; print(s.DEFAULT_FROM_EMAIL, "
                             "s.BACKUP_DIR.name, s.EMAIL_PORT, s.CACHES['default']['LOCATION'])",
                             DEFAULT_FROM_EMAIL="", BACKUP_DIR="", EMAIL_PORT="", CACHE_LOCATION="", STATIC_ROOT="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1],
                         "MAKRON <support@makron.example> backups 587 makron_cache")

    def test_no_secret_key_stops_the_site_from_starting(self):
        result = self.manage("check", SECRET_KEY="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SECRET_KEY is not set", result.stderr)

    def test_an_unknown_cache_is_refused(self):
        result = self.manage("check", CACHE_BACKEND="memcache")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CACHE_BACKEND must be one of", result.stderr)
