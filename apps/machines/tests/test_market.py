from datetime import timedelta

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.companies.models import Company
from apps.machines.models import Block, Machine, SavedMachine
from apps.machines.search import search

from .helpers import category, machine, provider, today


def names(queryset):
    return [m.name for m in queryset]


class SearchTests(TestCase):
    def setUp(self):
        bengal = provider(name="Bengal Precision")
        coastal = provider("coastal@example.com", name="Coastal Packaging", district="Chattogram", city="Kalurghat",
                           division="Chattogram")
        self.mill = machine(bengal, name="CNC Mill", rate=1500000, capacity=40, condition="excellent")
        self.laser = machine(bengal, name="Fibre Laser", category=category("Laser Cutting"), rate=2800000,
                             partner_on=True, share_model="either", share_pct=20, mode="both",
                             stock_photo="laser-cutting-machine", capacity=120)
        self.wrap = machine(coastal, name="Flow Wrap", category=category("Packaging", "Food & Agro-processing"), rate=1000000,
                            availability="limited", location="Kalurghat", mode="offsite", brand="Ilapak")
        self.partner = machine(coastal, name="Blow Moulder", category=category("Blow Molding"), fixed_on=False,
                               rate=None, partner_on=True, share_model="revenue", share_pct=18, condition="fair")
        machine(bengal, name="Hidden", is_published=False)

    def run_search(self, **data):
        return names(search(data))

    def test_listing_rule_applies(self):
        self.assertEqual(len(self.run_search()), 4)
        self.assertNotIn("Hidden", self.run_search())

    def test_every_word_must_match_somewhere(self):
        self.assertEqual(self.run_search(q="laser bengal"), ["Fibre Laser"])
        self.assertEqual(self.run_search(q="ilapak"), ["Flow Wrap"])
        self.assertEqual(self.run_search(q="laser coastal"), [])

    def test_filters(self):
        packaging = category("Packaging", "Food & Agro-processing")
        cases = [
            (dict(industry=packaging.industry), {"Flow Wrap"}),
            (dict(category=category("Laser Cutting")), {"Fibre Laser"}),
            (dict(location="chattogram"), {"Flow Wrap", "Blow Moulder"}),
            (dict(availability="limited"), {"Flow Wrap"}),
            (dict(condition="fair"), {"Blow Moulder"}),
            (dict(access="fixed"), {"CNC Mill", "Fibre Laser", "Flow Wrap"}),
            (dict(access="partner"), {"Fibre Laser", "Blow Moulder"}),
            (dict(mode="offsite"), {"Fibre Laser", "Flow Wrap"}),
            (dict(min=12000, max=20000), {"CNC Mill"}),
            (dict(capacity=100), {"Fibre Laser"}),
        ]
        for data, expected in cases:
            with self.subTest(data):
                self.assertEqual(set(self.run_search(**data)), expected)

    def test_dates_leave_out_blocked_and_unavailable_machines(self):
        start = today() + timedelta(days=5)
        Block.objects.create(machine=self.mill, start=start, end=start + timedelta(days=2))
        Machine.objects.filter(pk=self.wrap.pk).update(availability="unavailable")
        found = self.run_search(start=start + timedelta(days=1), end=start + timedelta(days=4))
        self.assertNotIn("CNC Mill", found)
        self.assertNotIn("Flow Wrap", found)
        self.assertIn("CNC Mill", self.run_search(start=start + timedelta(days=3), end=start + timedelta(days=4)))

    def test_sorts(self):
        self.assertEqual(self.run_search(sort="low"), ["Flow Wrap", "CNC Mill", "Fibre Laser", "Blow Moulder"])
        self.assertEqual(self.run_search(sort="high"), ["Fibre Laser", "CNC Mill", "Flow Wrap", "Blow Moulder"])
        self.assertEqual(self.run_search(sort="recent")[0], "Blow Moulder")
        # Recommended: available + photo + both models first; limited availability last.
        recommended = self.run_search(sort="recommended")
        self.assertEqual(recommended[0], "Fibre Laser")
        self.assertEqual(recommended[-1], "Flow Wrap")

    def test_explore_page_with_filters_and_paging(self):
        response = self.client.get(reverse("core:explore"), {"q": "laser"})
        self.assertContains(response, "Fibre Laser")
        self.assertNotContains(response, "CNC Mill")
        self.assertEqual(response.context["form"].active, 1)
        for i in range(12):
            machine(Company.objects.get(name="Bengal Precision"), name=f"Extra {i}")
        response = self.client.get(reverse("core:explore"), {"access": "fixed", "page": 2})
        self.assertEqual(response.context["page"].number, 2)
        self.assertContains(response, "access=fixed&amp;page=1")

    def test_bad_values_are_ignored(self):
        response = self.client.get(reverse("core:explore"), {"min": "abc", "industry": "999", "page": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"].number, 1)


class MachinePageTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.machine = machine(self.company, stock_photo="cnc-milling-machine")
        self.url = reverse("machines:detail", args=[self.machine.pk])

    def test_public_page_shows_details_and_terms(self):
        response = self.client.get(self.url)
        self.assertContains(response, "CNC Mill")
        self.assertContains(response, "৳15,000")
        self.assertContains(response, "Provider supplies one trained operator")
        self.assertContains(response, "Wikimedia Commons")
        self.assertContains(response, "fullcalendar/6.1.22/index.global.min.js")
        self.assertContains(response, 'id="cal-events"')

    def test_page_in_bangla(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "bn"
        response = self.client.get(self.url)
        self.assertContains(response, "৳১৫,০০০")
        self.assertContains(response, "প্রদানকারী একজন প্রশিক্ষিত অপারেটর দেবেন")

    def test_unlisted_machine_is_404_for_others_but_visible_to_owner_and_admin(self):
        Machine.objects.filter(pk=self.machine.pk).update(status=Machine.Status.PENDING)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_login(make_user(User.Role.RENTER, email="r@example.com"))
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_login(self.company.user)
        self.assertContains(self.client.get(self.url), "Waiting for approval")
        self.client.force_login(make_user(User.Role.ADMIN, email="a@example.com"))
        self.assertContains(self.client.get(self.url), "Approve listing")

    def test_removed_machine_is_404_even_for_owner(self):
        Machine.objects.filter(pk=self.machine.pk).update(is_removed=True)
        self.client.force_login(self.company.user)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_request_buttons_follow_the_access_models(self):
        self.client.force_login(make_user(User.Role.RENTER, email="r@example.com"))
        response = self.client.get(self.url)
        self.assertContains(response, reverse("rentals:rent", args=[self.machine.pk]))
        self.assertContains(response, "The owner has not opened this machine for production partnerships.")
        self.assertNotContains(response, reverse("partnerships:propose", args=[self.machine.pk]))
        Machine.objects.filter(pk=self.machine.pk).update(partner_on=True, share_model="either")
        self.assertContains(self.client.get(self.url), reverse("partnerships:propose", args=[self.machine.pk]))

    def test_home_page_shows_listed_machines(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(response, "Machines available now")
        self.assertContains(response, self.url)


class SavedMachineTests(TestCase):
    def setUp(self):
        self.machine = machine(provider())
        self.renter = make_user(User.Role.RENTER, email="r@example.com")
        self.url = reverse("machines:save", args=[self.machine.pk])

    def test_renter_saves_and_unsaves(self):
        self.client.force_login(self.renter)
        response = self.client.post(self.url, {"next": "/explore/?q=cnc"})
        self.assertRedirects(response, "/explore/?q=cnc")
        self.assertTrue(SavedMachine.objects.filter(user=self.renter, machine=self.machine).exists())
        saved = self.client.get(reverse("workspace:sme", args=["saved"]))
        self.assertContains(saved, "CNC Mill")
        self.assertContains(saved, "★ Saved")
        self.client.post(self.url)
        self.assertFalse(SavedMachine.objects.exists())

    def test_unsafe_next_is_ignored(self):
        self.client.force_login(self.renter)
        response = self.client.post(self.url, {"next": "https://evil.example/"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(response["Location"].startswith("https://evil"))

    def test_only_renters_save_listed_machines(self):
        self.client.post(self.url)
        self.assertFalse(SavedMachine.objects.exists())
        self.client.force_login(make_user(User.Role.PROVIDER, email="p@example.com"))
        self.client.post(self.url)
        self.assertFalse(SavedMachine.objects.exists())
        Machine.objects.filter(pk=self.machine.pk).update(is_published=False)
        self.client.force_login(self.renter)
        self.assertEqual(self.client.post(self.url).status_code, 404)

    def test_saved_page_counts_machines_that_left_the_marketplace(self):
        SavedMachine.objects.create(user=self.renter, machine=self.machine)
        Machine.objects.filter(pk=self.machine.pk).update(is_published=False)
        self.client.force_login(self.renter)
        response = self.client.get(reverse("workspace:sme", args=["saved"]))
        self.assertEqual(response.context["hidden"], 1)
        self.assertContains(response, "You have not saved a machine yet")


class SeedTests(TestCase):
    def test_seed_demo_adds_machines(self):
        from django.core.management import call_command
        from io import StringIO
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Machine.objects.count(), 12)
        self.assertEqual(Machine.objects.listed().count(), 10)
        self.assertTrue(SavedMachine.objects.exists())
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(Machine.objects.count(), 12)
