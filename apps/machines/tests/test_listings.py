import io
import shutil
import tempfile
from datetime import timedelta

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.companies.models import Company
from apps.content.models import SiteSettings
from apps.core.templatetags.makron import money
from apps.machines import services
from apps.machines.forms import BlockForm, MachineForm
from apps.machines.models import STANDARD_TERMS, Block, Machine, MaintenanceRecord, SavedMachine

from .helpers import form_data, machine, provider, today

MEDIA = tempfile.mkdtemp()


def png(name="photo.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "orange").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class ListedRuleTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.machine = machine(self.company)

    def test_approved_published_machine_of_verified_company_is_listed(self):
        self.assertIn(self.machine, Machine.objects.listed())
        self.assertTrue(self.machine.is_listed)

    def test_each_condition_hides_the_listing(self):
        cases = {
            "pending": {"status": Machine.Status.PENDING},
            "rejected": {"status": Machine.Status.REJECTED},
            "hidden": {"is_published": False},
            "removed": {"is_removed": True},
        }
        for label, change in cases.items():
            with self.subTest(label):
                Machine.objects.filter(pk=self.machine.pk).update(**change)
                self.assertNotIn(self.machine, Machine.objects.listed())
                Machine.objects.filter(pk=self.machine.pk).update(status="approved", is_published=True, is_removed=False)

    def test_unverified_company_or_inactive_user_hides_the_listing(self):
        Company.objects.filter(pk=self.company.pk).update(status=Company.Status.PENDING)
        self.assertFalse(Machine.objects.listed().exists())
        Company.objects.filter(pk=self.company.pk).update(status=Company.Status.VERIFIED)
        User.objects.filter(pk=self.company.user_id).update(is_active=False)
        self.assertFalse(Machine.objects.listed().exists())

    def test_day_price_for_each_unit(self):
        for unit, rate, per_day in [("day", 300000, 300000), ("hour", 50000, 400000), ("month", 3000000, 100000)]:
            with self.subTest(unit):
                Machine.objects.filter(pk=self.machine.pk).update(rate_unit=unit, rate=rate)
                fresh = Machine.objects.with_day_price().get(pk=self.machine.pk)
                self.assertEqual(fresh.day_price, per_day)
                self.assertEqual(fresh.per_day, per_day)
        Machine.objects.filter(pk=self.machine.pk).update(fixed_on=False, partner_on=True)
        self.assertIsNone(Machine.objects.with_day_price().get(pk=self.machine.pk).day_price)

    def test_code_and_money(self):
        self.assertEqual(self.machine.code, f"MKR-M-{self.machine.pk:05d}")
        self.assertEqual(money(123456750), "৳12,34,567.50")
        self.assertEqual(money(280000), "৳2,800")
        self.assertEqual(money(None), "—")


@override_settings(MEDIA_ROOT=MEDIA)
class ListingFormTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(MEDIA, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.company = provider()
        self.client.force_login(self.company.user)

    def test_add_listing_waits_for_approval(self):
        response = self.client.post(reverse("workspace:owner", args=["add-equipment"]), form_data())
        listing = Machine.objects.get(name="Laser Cutter")
        self.assertRedirects(response, reverse("machines:detail", args=[listing.pk]))
        self.assertEqual(listing.status, Machine.Status.PENDING)
        self.assertEqual(listing.rate, 280000)
        self.assertEqual(listing.t_operator, STANDARD_TERMS["t_operator"])
        self.assertFalse(listing.is_listed)

    def test_without_approval_setting_listing_goes_live_at_once(self):
        settings = SiteSettings.load()
        settings.machines_need_approval = False
        settings.save()
        self.client.post(reverse("workspace:owner", args=["add-equipment"]), form_data())
        self.assertTrue(Machine.objects.get(name="Laser Cutter").is_listed)

    def test_unverified_company_saves_a_draft_that_appears_after_verification(self):
        Company.objects.filter(pk=self.company.pk).update(status=Company.Status.PENDING)
        settings = SiteSettings.load()
        settings.machines_need_approval = False
        settings.save()
        self.client.post(reverse("workspace:owner", args=["add-equipment"]), form_data())
        listing = Machine.objects.get(name="Laser Cutter")
        self.assertFalse(listing.is_listed)
        self.assertEqual(listing.listing_state[0], "Draft until the company is verified")
        Company.objects.filter(pk=self.company.pk).update(status=Company.Status.VERIFIED)
        self.assertTrue(Machine.objects.get(pk=listing.pk).is_listed)

    def test_provider_without_company_is_sent_to_company_profile(self):
        self.client.force_login(make_user(User.Role.PROVIDER, email="new@example.com"))
        response = self.client.get(reverse("workspace:owner", args=["add-equipment"]))
        self.assertContains(response, reverse("workspace:owner", args=["company-profile"]))
        self.assertNotContains(response, 'enctype="multipart/form-data"')

    def test_validation_rules(self):
        cases = {
            "no access model": (dict(fixed_on=None), "__all__"),
            "fixed without rate": (dict(rate=""), "rate"),
            "partner without share": (dict(fixed_on=None, partner_on="on", share_model="revenue", share_pct=""), "share_pct"),
            "share out of range": (dict(partner_on="on", share_model="either", share_pct="100"), "share_pct"),
            "min above max": (dict(min_days="10", max_days="5"), "min_days"),
            "year too old": (dict(year="1900"), "year"),
            "future service": (dict(last_service=(today() + timedelta(days=3)).isoformat()), "last_service"),
            "salvage above price": (dict(purchase_date="2020-01-01", price="1000", salvage="2000", life_years="10"), "salvage"),
            "asset details incomplete": (dict(price="1000"), "purchase_date"),
        }
        for label, (change, field) in cases.items():
            with self.subTest(label):
                form = MachineForm(form_data(**change), company=self.company)
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_photos_upload_remove_and_limit(self):
        data = form_data(stock_photo="")
        data["new_photos"] = [png("a.png"), png("b.png")]
        self.client.post(reverse("workspace:owner", args=["add-equipment"]), data)
        listing = Machine.objects.get(name="Laser Cutter")
        self.assertEqual(listing.photos.count(), 2)
        self.assertTrue(listing.photo_url.startswith("/media/machines/"))
        self.assertIsNone(listing.photo_credit)

        first = listing.photos.first()
        data = form_data(stock_photo="")
        data["remove_photos"] = [first.pk]
        self.client.post(reverse("machines:edit", args=[listing.pk]), data)
        self.assertEqual(listing.photos.count(), 1)

        form = MachineForm(form_data(), {"new_photos": [png(f"{i}.png") for i in range(6)]},
                           instance=listing, company=self.company)
        self.assertFalse(form.is_valid())
        self.assertIn("new_photos", form.errors)

    def test_bad_file_is_refused(self):
        form = MachineForm(form_data(), {"new_photos": [SimpleUploadedFile("x.png", b"not an image", "image/png")]},
                           company=self.company)
        self.assertFalse(form.is_valid())

    def test_stock_photo_shows_credit(self):
        listing = machine(self.company, stock_photo="cnc-milling-machine")
        self.assertEqual(listing.photo_url, "/static/img/equipment/cnc-milling-machine.jpg")
        self.assertIn("commons.wikimedia.org", listing.photo_credit["page"])

    def test_editing_a_rejected_listing_sends_it_back(self):
        listing = machine(self.company, name="Laser Cutter", status=Machine.Status.REJECTED, review_note="Blurry")
        self.client.post(reverse("machines:edit", args=[listing.pk]), form_data())
        listing.refresh_from_db()
        self.assertEqual(listing.status, Machine.Status.PENDING)
        self.assertEqual(listing.review_note, "")

    def test_other_providers_machine_cannot_be_edited(self):
        other = machine(provider("other@example.com", name="Other Works"))
        for name in ("machines:edit", "machines:calendar"):
            self.assertEqual(self.client.get(reverse(name, args=[other.pk])).status_code, 404)
        response = self.client.post(reverse("workspace:owner", args=["equipment"]),
                                    {"machine": other.pk, "action": "remove"})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(Machine.objects.get(pk=other.pk).is_removed)


class MyEquipmentTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.machine = machine(self.company)
        self.client.force_login(self.company.user)
        self.url = reverse("workspace:owner", args=["equipment"])

    def test_list_shows_machines(self):
        response = self.client.get(self.url)
        self.assertContains(response, "CNC Mill")
        self.assertContains(response, "Published")

    def test_availability_hide_publish_remove(self):
        self.client.post(self.url, {"machine": self.machine.pk, "action": "availability", "availability": "limited"})
        self.assertEqual(Machine.objects.get(pk=self.machine.pk).availability, "limited")
        self.client.post(self.url, {"machine": self.machine.pk, "action": "hide"})
        self.assertFalse(Machine.objects.get(pk=self.machine.pk).is_listed)
        self.client.post(self.url, {"machine": self.machine.pk, "action": "publish"})
        self.assertTrue(Machine.objects.get(pk=self.machine.pk).is_listed)

        renter = make_user(User.Role.RENTER, email="r@example.com")
        SavedMachine.objects.create(user=renter, machine=self.machine)
        self.client.post(self.url, {"machine": self.machine.pk, "action": "remove"})
        self.assertTrue(Machine.objects.get(pk=self.machine.pk).is_removed)
        self.assertFalse(SavedMachine.objects.exists())
        self.assertNotContains(self.client.get(self.url), "CNC Mill")

    def test_unverified_company_cannot_publish(self):
        Company.objects.filter(pk=self.company.pk).update(status=Company.Status.INFO_REQUESTED)
        with self.assertRaises(services.ListingError):
            services.publish(Machine.objects.get(pk=self.machine.pk), True)

    def test_menu_count_of_waiting_listings_for_admin(self):
        machine(self.company, name="Waiting", status=Machine.Status.PENDING)
        admin = make_user(User.Role.ADMIN, email="admin@example.com")
        self.client.force_login(admin)
        response = self.client.get(reverse("workspace:admin", args=["machines"]))
        self.assertEqual(response.context["menu_counts"]["machines"], 1)


class CalendarTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.machine = machine(self.company)
        self.client.force_login(self.company.user)
        self.url = reverse("machines:calendar", args=[self.machine.pk])

    def test_block_dates_and_overlap(self):
        start = today() + timedelta(days=2)
        response = self.client.post(self.url, {"action": "block", "block-start": start.isoformat(),
                                               "block-end": (start + timedelta(days=2)).isoformat(),
                                               "block-reason": "maintenance"})
        self.assertRedirects(response, self.url)
        self.assertEqual(self.machine.blocks.count(), 1)
        form = BlockForm({"start": (start + timedelta(days=1)).isoformat(), "end": (start + timedelta(days=5)).isoformat(),
                          "reason": "personal"}, machine=self.machine)
        self.assertFalse(form.is_valid())
        form = BlockForm({"start": (today() - timedelta(days=1)).isoformat(), "end": today().isoformat(),
                          "reason": "personal"}, machine=self.machine)
        self.assertFalse(form.is_valid())
        page = self.client.get(self.url)
        self.assertEqual(page.context["events"][0]["end"], (start + timedelta(days=3)).isoformat())
        block = Block.objects.get()
        self.client.post(self.url, {"action": "unblock", "block": block.pk})
        self.assertFalse(Block.objects.exists())

    def test_maintenance_record_updates_last_service(self):
        day = today() - timedelta(days=4)
        self.client.post(self.url, {"action": "log", "log-date": day.isoformat(), "log-description": "Oil change",
                                    "log-cost": "1200"})
        self.assertEqual(Machine.objects.get(pk=self.machine.pk).last_service, day)
        self.assertEqual(MaintenanceRecord.objects.get().cost, 120000)
        # An older record does not move Last Service back.
        self.client.post(self.url, {"action": "log", "log-date": (day - timedelta(days=30)).isoformat(),
                                    "log-description": "Belt", "log-cost": ""})
        self.assertEqual(Machine.objects.get(pk=self.machine.pk).last_service, day)

    def test_maintenance_page_for_all_machines(self):
        url = reverse("workspace:owner", args=["maintenance"])
        self.client.post(url, {"action": "log", "machine": self.machine.pk, "date": today().isoformat(),
                               "description": "Spindle check", "cost": "500"})
        response = self.client.get(url)
        self.assertContains(response, "Spindle check")
        self.assertEqual(response.context["total"], 50000)


class AdminDecisionTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.machine = machine(self.company, status=Machine.Status.PENDING)
        self.client.force_login(make_user(User.Role.ADMIN, email="admin@example.com"))
        self.url = reverse("machines:decide", args=[self.machine.pk])

    def test_approve_sends_email_and_lists_machine(self):
        response = self.client.post(self.url, {"action": "approve"})
        self.assertRedirects(response, reverse("machines:detail", args=[self.machine.pk]))
        self.assertTrue(Machine.objects.get(pk=self.machine.pk).is_listed)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("approved", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, [self.company.user.email])

    def test_reject_needs_a_note(self):
        self.client.post(self.url, {"action": "reject", "note": ""})
        self.assertEqual(Machine.objects.get(pk=self.machine.pk).status, Machine.Status.PENDING)
        self.client.post(self.url, {"action": "reject", "note": "Photos missing"})
        rejected = Machine.objects.get(pk=self.machine.pk)
        self.assertEqual(rejected.status, Machine.Status.REJECTED)
        self.assertIn("Photos missing", mail.outbox[-1].body)

    def test_admin_list_and_data(self):
        self.assertContains(self.client.get(reverse("workspace:admin", args=["machines"])), "machines-table")
        response = self.client.get(reverse("machines:data"), {"draw": 1, "start": 0, "length": 10, "status": "pending"})
        self.assertEqual(response.json()["recordsFiltered"], 1)

    def test_only_admins_decide(self):
        self.client.force_login(self.company.user)
        self.client.post(self.url, {"action": "approve"})
        self.assertEqual(Machine.objects.get(pk=self.machine.pk).status, Machine.Status.PENDING)


class AdminListFromPrototypeTests(TestCase):
    def setUp(self):
        self.admin = make_user(User.Role.ADMIN, email="boss@example.com")
        self.machine = machine(provider(), status=Machine.Status.PENDING)
        self.client.force_login(self.admin)

    def test_list_rows_have_approve_and_reject(self):
        response = self.client.get(reverse("machines:data"), {"draw": "1", "start": "0", "length": "25",
                                                              "order[0][column]": "0", "order[0][dir]": "asc",
                                                              "columns[0][data]": "status"})
        row = response.json()["data"][0]
        self.assertIn("Approve", row["actions"])
        self.assertIn('data-dialog="machine-reject"', row["actions"])
        self.assertContains(self.client.get("/admin/machines/"), 'id="dlg-machine-reject"')

    def test_reject_from_the_list_returns_to_it(self):
        url = reverse("machines:decide", args=[self.machine.pk])
        response = self.client.post(url, {"action": "reject", "note": "Photos missing", "next": "/admin/machines/"})
        self.assertRedirects(response, "/admin/machines/", fetch_redirect_response=False)
        self.machine.refresh_from_db()
        self.assertEqual(self.machine.status, Machine.Status.REJECTED)
        response = self.client.post(url, {"action": "approve", "next": "https://evil.example/admin/"})
        self.assertRedirects(response, reverse("machines:detail", args=[self.machine.pk]), fetch_redirect_response=False)
