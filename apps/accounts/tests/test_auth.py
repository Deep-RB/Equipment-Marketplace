import re

from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.throttle import PER_ACCOUNT

from .helpers import PASSWORD, make_user

SIGNUP = {"role": "provider", "name": "Rahim Uddin", "email": "Rahim@Example.com",
          "phone": "+880 1712-345678", "password": PASSWORD}


class SignUpTests(TestCase):
    def test_sign_up_creates_user_logs_in_and_sends_email_code(self):
        response = self.client.post(reverse("accounts:register"), SIGNUP)
        self.assertRedirects(response, reverse("accounts:verify"))
        user = User.objects.get()
        self.assertEqual(user.email, "rahim@example.com")
        self.assertEqual(user.phone, "01712345678")
        self.assertEqual(user.role, User.Role.PROVIDER)
        self.assertFalse(user.email_verified)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["rahim@example.com"])
        self.assertRegex(mail.outbox[0].body, r"\b\d{6}\b")

    def test_sign_up_rejects_duplicate_email_any_case(self):
        make_user(email="rahim@example.com")
        response = self.client.post(reverse("accounts:register"), SIGNUP)
        self.assertContains(response, "This email is already registered")
        self.assertEqual(User.objects.count(), 1)

    def test_sign_up_validates_phone_password_and_role(self):
        data = {**SIGNUP, "phone": "12345", "password": "short", "role": "admin"}
        response = self.client.post(reverse("accounts:register"), data)
        self.assertContains(response, "Enter a Bangladesh mobile number")
        self.assertContains(response, "at least 8 characters")
        self.assertContains(response, "Select a valid choice")
        self.assertFalse(User.objects.exists())

    def test_role_can_be_preselected_from_the_link(self):
        response = self.client.get(reverse("accounts:register") + "?role=provider")
        self.assertRegex(response.content.decode(), r'value="provider"\s+required\s+checked')

    def test_signed_in_users_are_sent_to_their_workspace(self):
        user = make_user(User.Role.RENTER)
        self.client.force_login(user)
        self.assertRedirects(self.client.get(reverse("accounts:register")), user.home_url)
        self.assertRedirects(self.client.get(reverse("accounts:login")), user.home_url)


class LoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user(User.Role.RENTER, email="renter@example.com")

    def login(self, password=PASSWORD, email="Renter@Example.com", **extra):
        return self.client.post(reverse("accounts:login"), {"email": email, "password": password, **extra})

    def test_login_goes_to_role_workspace(self):
        self.assertRedirects(self.login(), "/sme/overview/")

    def test_login_follows_safe_next_only(self):
        self.assertRedirects(self.login(next="/sme/settings/"), "/sme/settings/")
        self.client.logout()
        self.assertRedirects(self.login(next="https://evil.example.com/"), "/sme/overview/")

    def test_wrong_password_is_refused(self):
        response = self.login(password="wrong-password")
        self.assertContains(response, "Incorrect email or password")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_too_many_failures_block_even_the_right_password(self):
        for _ in range(PER_ACCOUNT):
            self.login(password="wrong-password")
        response = self.login()
        self.assertContains(response, "Too many failed attempts")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_suspended_account_is_told_so_only_with_right_password(self):
        self.user.is_active = False
        self.user.save()
        self.assertContains(self.login(), "This account is suspended")
        self.assertContains(self.login(password="wrong-password"), "Incorrect email or password")

    def test_logout_needs_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("accounts:logout")), "/")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_header_shows_dashboard_and_logout_when_signed_in(self):
        self.client.force_login(self.user)
        response = self.client.get("/")
        self.assertContains(response, 'href="/sme/overview/"')
        self.assertContains(response, reverse("accounts:logout"))
        self.assertNotContains(response, 'href="/login/"')


class PasswordResetTests(TestCase):
    def reset(self, email):
        return self.client.post(reverse("accounts:password_reset"), {"email": email})

    def test_reset_link_sets_a_new_password(self):
        user = make_user(email="owner@example.com")
        self.assertRedirects(self.reset("owner@example.com"), reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        link = re.search(r"https?://[^/]+(/password-reset/\S+/)", mail.outbox[0].body).group(1)
        response = self.client.get(link, follow=True)  # Django swaps the token for a session marker
        self.assertContains(response, "Set new password")
        response = self.client.post(response.redirect_chain[-1][0],
                                    {"new_password1": "Another-strong-2026", "new_password2": "Another-strong-2026"})
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("Another-strong-2026"))

    def test_unknown_email_and_admins_get_no_email(self):
        make_user(User.Role.ADMIN, email="boss@example.com")
        self.assertRedirects(self.reset("nobody@example.com"), reverse("accounts:password_reset_done"))
        self.assertRedirects(self.reset("boss@example.com"), reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_bad_link_says_so(self):
        response = self.client.get("/password-reset/MQ/bad-token/")
        self.assertContains(response, "Reset link is invalid or expired")
