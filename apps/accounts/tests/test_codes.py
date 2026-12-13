from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts import codes
from apps.accounts.models import ContactCode
from apps.accounts.phone import normalize_bd_mobile

from .helpers import last_code, make_user


class PhoneNumberTests(SimpleTestCase):
    def test_forms_of_the_same_number(self):
        for raw in ["01712345678", "+8801712345678", "8801712345678", "017 1234-5678"]:
            self.assertEqual(normalize_bd_mobile(raw), "01712345678")

    def test_invalid_numbers(self):
        for raw in ["", "0171234567", "01212345678", "+4479460000", "phone"]:
            with self.assertRaises(ValidationError):
                normalize_bd_mobile(raw)


class EmailCodeTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def send(self, channel="email"):
        return self.client.post(reverse("accounts:verify"), {"channel": channel, "action": "send"}, follow=True)

    def confirm(self, code, channel="email"):
        return self.client.post(reverse("accounts:verify"),
                                {"channel": channel, "action": "confirm", f"{channel}-code": code}, follow=True)

    def test_right_code_verifies_email(self):
        self.send()
        code = last_code()
        record = ContactCode.objects.get()
        self.assertNotIn(code, record.code_hash)
        self.assertContains(self.confirm(code), "Email verified")
        self.user.refresh_from_db()
        self.assertTrue(self.user.email_verified)
        self.assertIsNotNone(ContactCode.objects.get().used_at)

    def test_wrong_codes_lock_after_five_tries(self):
        self.send()
        code = last_code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(codes.MAX_ATTEMPTS):
            self.assertContains(self.confirm(wrong), "Incorrect code")
        self.assertContains(self.confirm(code), "Too many wrong codes")
        self.user.refresh_from_db()
        self.assertFalse(self.user.email_verified)

    def test_expired_code_is_refused(self):
        self.send()
        code = last_code()
        ContactCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertContains(self.confirm(code), "This code has expired")

    def test_new_code_only_once_a_minute_and_replaces_the_old_one(self):
        self.send()
        first = last_code()
        self.assertContains(self.send(), "Please wait")
        self.assertEqual(len(mail.outbox), 1)
        ContactCode.objects.update(created_at=timezone.now() - timedelta(minutes=2))
        self.send()
        self.assertEqual(len(mail.outbox), 2)
        second = last_code()
        if first != second:
            self.assertContains(self.confirm(first), "Incorrect code")
        self.assertContains(self.confirm(second), "Email verified")

    def test_verify_page_needs_login(self):
        self.client.logout()
        response = self.client.get(reverse("accounts:verify"))
        self.assertRedirects(response, reverse("accounts:login") + "?next=" + reverse("accounts:verify"))


class PhoneCodeTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    @override_settings(SMS_BACKEND="")
    def test_phone_verification_off_without_sms_gateway(self):
        response = self.client.get(reverse("accounts:verify"))
        self.assertContains(response, "Phone verification by SMS is not available yet.")
        with self.assertRaises(codes.CodeError):
            codes.issue(self.user, codes.PHONE)

    @override_settings(SMS_BACKEND="console")
    def test_console_sms_verifies_phone(self):
        with mock.patch("apps.accounts.codes.send_sms") as send:
            codes.issue(self.user, codes.PHONE)
        phone, text = send.call_args.args
        self.assertEqual(phone, "01712345678")
        code = next(word for word in text.replace(".", " ").split() if word.isdigit() and len(word) == 6)
        codes.confirm(self.user, codes.PHONE, code)
        self.user.refresh_from_db()
        self.assertTrue(self.user.phone_verified)
