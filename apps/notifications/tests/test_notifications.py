from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.companies.models import Company
from apps.machines.tests.helpers import machine, provider, today
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.rentals.tests.test_rentals import form, renter


class NotificationTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.owner = self.company.user
        self.machine = machine(self.company, min_days=1, max_days=30)
        self.renter = renter()
        self.start = today() + timedelta(days=3)

    def request_rental(self):
        self.client.force_login(self.renter)
        self.client.post(reverse("rentals:rent", args=[self.machine.pk]),
                         form(self.start, self.start + timedelta(days=2)))

    def test_new_request_is_recorded_and_counted(self):
        self.request_rental()
        note = Notification.objects.get(user=self.owner)
        self.assertEqual(note.kind, Notification.Kind.REQUESTS)
        self.assertEqual(note.text, "New rental request received")
        self.client.force_login(self.owner)
        page = self.client.get(reverse("workspace:owner", args=["notifications"]))
        self.assertContains(page, "New rental request received")
        self.assertContains(page, 'class="count"')          # the unread count beside Dashboard
        response = self.client.post(reverse("notifications:open", args=[note.pk]))
        self.assertRedirects(response, note.link, fetch_redirect_response=False)
        note.refresh_from_db()
        self.assertTrue(note.is_read)

    def test_mark_all_read(self):
        notify(self.owner, "A rental was cancelled", "/x/")
        notify(self.owner, "New message", "/y/")
        self.client.force_login(self.owner)
        self.client.post(reverse("workspace:owner", args=["notifications"]))
        self.assertFalse(Notification.objects.filter(user=self.owner, read_at__isnull=True).exists())

    def test_preference_turns_off_app_and_email(self):
        self.owner.notify_requests = False
        self.owner.save()
        mail.outbox.clear()
        self.request_rental()
        self.assertFalse(Notification.objects.filter(user=self.owner).exists())
        self.assertFalse([m for m in mail.outbox if self.owner.email in m.to])

    def test_other_peoples_notifications_are_private(self):
        note = notify(self.owner, "New message", "/x/")
        self.client.force_login(self.renter)
        self.assertEqual(self.client.post(reverse("notifications:open", args=[note.pk])).status_code, 404)

    def test_unsafe_link_falls_back_to_the_list(self):
        note = notify(self.owner, "New message", "https://evil.example.com/")
        self.client.force_login(self.owner)
        response = self.client.post(reverse("notifications:open", args=[note.pk]))
        self.assertEqual(response["Location"], reverse("workspace:owner", args=["notifications"]))

    def test_submitting_for_verification_tells_administrators(self):
        import shutil
        import tempfile

        from apps.companies import services
        from apps.companies.tests.test_companies import add_document
        folder = tempfile.mkdtemp(prefix="makron-test-")
        self.enterContext(override_settings(PRIVATE_MEDIA_ROOT=folder))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        admin = make_user(User.Role.ADMIN, email="admin@example.com")
        company = provider(email="new@example.com", status=Company.Status.REJECTED, name="New Works")
        add_document(company)
        services.submit(company, company.user)
        self.assertTrue(Notification.objects.filter(user=admin, text="A company is waiting for verification").exists())

    def test_preferences_are_saved(self):
        self.client.force_login(self.renter)
        response = self.client.post(reverse("workspace:sme", args=["settings"]),
                                    {"form": "prefs", "notify_requests": "on", "show_phone": ""})
        self.assertEqual(response.status_code, 302)
        self.renter.refresh_from_db()
        self.assertTrue(self.renter.notify_requests)
        self.assertFalse(self.renter.notify_proposals)
        self.assertFalse(self.renter.show_phone)

    def test_admin_settings_show_only_verification(self):
        admin = make_user(User.Role.ADMIN, email="admin@example.com")
        self.client.force_login(admin)
        page = self.client.get(reverse("workspace:admin", args=["settings"]))
        self.assertContains(page, 'name="notify_verification"')
        self.assertNotContains(page, 'name="notify_requests"')

    def test_hidden_phone(self):
        self.renter.show_phone = False
        self.renter.save()
        self.request_rental()
        rental = self.machine.rentals.get()
        self.client.force_login(self.owner)
        page = self.client.get(reverse("rentals:detail", args=[rental.pk]))
        self.assertContains(page, "Hidden by privacy setting")
        self.assertNotContains(page, "01812345678")
        self.client.force_login(self.renter)
        self.assertContains(self.client.get(reverse("rentals:detail", args=[rental.pk])), "01812345678")
