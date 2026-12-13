from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import PASSWORD, make_user
from apps.workspace.menus import WORKSPACES


class AccessTests(TestCase):
    def setUp(self):
        self.users = {
            "owner": make_user(User.Role.PROVIDER),
            "sme": make_user(User.Role.RENTER),
            "admin": make_user(User.Role.ADMIN),
        }

    def test_anonymous_visitors_are_sent_to_login(self):
        response = self.client.get("/owner/overview/")
        self.assertRedirects(response, "/login/?next=/owner/overview/")

    def test_dashboard_link_goes_to_own_workspace(self):
        for space, user in self.users.items():
            self.client.force_login(user)
            self.assertRedirects(self.client.get(reverse("workspace:home")), f"/{space}/overview/")
            self.assertRedirects(self.client.get(f"/{space}/"), f"/{space}/overview/")

    def test_each_role_sees_only_its_own_workspace(self):
        for space, user in self.users.items():
            self.client.force_login(user)
            for other in WORKSPACES:
                status = self.client.get(f"/{other}/overview/").status_code
                self.assertEqual(status, 200 if other == space else 403, f"{user.role} on /{other}/")

    def test_wrong_role_page_points_home(self):
        self.client.force_login(self.users["sme"])
        response = self.client.get("/admin/overview/")
        self.assertContains(response, "This page belongs to another role.", status_code=403)
        self.assertContains(response, 'href="/sme/overview/"', status_code=403)

    def test_every_menu_item_opens(self):
        for space, workspace in WORKSPACES.items():
            self.client.force_login(self.users[space])
            for item in workspace.items():
                with self.subTest(space=space, section=item.section):
                    response = self.client.get(f"/{space}/{item.section}/")
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, 'class="on" aria-current="page"')
                    if item.phase:
                        self.assertContains(response, f"It arrives in Phase {item.phase}.")

    def test_unknown_section_is_404(self):
        self.client.force_login(self.users["owner"])
        self.assertEqual(self.client.get("/owner/nothing-here/").status_code, 404)

    def test_admin_menu_follows_the_prototype(self):
        from apps.workspace.menus import WORKSPACES
        admin = WORKSPACES["admin"]
        self.assertEqual([i.section for i in admin.nav], ["overview", "providers", "renters", "settings"])
        self.assertEqual([i.section for i in admin.more][:5], ["analytics", "companies", "users", "machines", "categories"])
        self.client.force_login(self.users["admin"])
        self.assertEqual(self.client.get("/admin/platform/").status_code, 404)

    def test_admin_overview_shows_the_prototype_numbers(self):
        self.client.force_login(self.users["admin"])
        page = self.client.get("/admin/overview/")
        for label in ("Total Providers", "Total Renters", "Pending Provider Applications",
                      "Approved Renters", "Recent verification activity"):
            self.assertContains(page, label)
        self.assertNotContains(page, "Recent sign-ups")


class SettingsTests(TestCase):
    def setUp(self):
        self.user = make_user(User.Role.RENTER)
        self.client.force_login(self.user)

    def test_update_name_and_phone_resets_phone_verification(self):
        from django.utils import timezone
        User.objects.filter(pk=self.user.pk).update(phone_verified_at=timezone.now())
        response = self.client.post("/sme/settings/", {"form": "profile", "name": "New Name", "phone": "+8801812345678"})
        self.assertRedirects(response, "/sme/settings/")
        self.user.refresh_from_db()
        self.assertEqual((self.user.name, self.user.phone), ("New Name", "01812345678"))
        self.assertIsNone(self.user.phone_verified_at)

    def test_invalid_phone_is_refused(self):
        response = self.client.post("/sme/settings/", {"form": "profile", "name": "X", "phone": "999"})
        self.assertContains(response, "Enter a Bangladesh mobile number")

    def test_change_password_keeps_you_signed_in(self):
        response = self.client.post("/sme/settings/", {
            "form": "password", "old_password": PASSWORD,
            "new_password1": "Brand-new-pass-2026", "new_password2": "Brand-new-pass-2026"})
        self.assertRedirects(response, "/sme/settings/")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Brand-new-pass-2026"))
        self.assertEqual(self.client.get("/sme/overview/").status_code, 200)
