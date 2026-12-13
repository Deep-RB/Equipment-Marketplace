from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.finance.assets import depreciation, suggest
from apps.machines.models import MaintenanceRecord, Machine
from apps.machines.tests.helpers import machine, provider, today
from apps.rentals.models import Payment
from apps.rentals.tests.test_rentals import RentalTestCase, renter


class MathTests(TestCase):
    """The prototype's numbers (makron/web/src/demo/server.ts: depreciation, price-suggestion)."""

    def test_straight_line_depreciation(self):
        d = depreciation(1_200_000, 200_000, Decimal(10), date(2020, 1, 15), date(2025, 1, 14))
        self.assertEqual((d["annual"], d["monthly"], d["age_months"], d["accumulated"], d["book_value"],
                          d["remaining_months"], d["remaining"], d["age"]),
                         (100_000, 8_333, 59, 491_666, 708_334, 61, (5, 1), (4, 11)))
        self.assertEqual(len(d["history"]), 11)
        self.assertEqual((d["history"][0]["book"], d["history"][0]["year"], d["history"][-1]["book"]),
                         (1_200_000, 2020, 200_000))
        self.assertEqual([h["past"] for h in d["history"][3:7]], [True, True, False, False])

    def test_after_its_useful_life_only_the_salvage_value_is_left(self):
        d = depreciation(500_000, 50_000, Decimal("2.5"), date(2010, 5, 20), date(2026, 12, 12))
        self.assertEqual((d["accumulated"], d["book_value"], d["remaining_months"]), (450_000, 50_000, 0))
        self.assertEqual(len(d["history"]), 4)

    def test_impossible_figures_give_nothing(self):
        self.assertIsNone(depreciation(100, 200, Decimal(5), date(2020, 1, 1)))
        self.assertIsNone(depreciation(100, 0, Decimal("0.05"), date(2020, 1, 1)))
        self.assertIsNone(depreciation(0, 0, Decimal(5), date(2020, 1, 1)))

    def test_price_suggestion(self):
        self.assertEqual(suggest(61_500_000, 2_000_000, 150, 50_000, 80_000, Decimal(20)),
                         {"daily": 664_000, "hourly": 83_000, "monthly": 17_264_000})


class DepreciationPageTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.owner = self.company.user
        self.lathe = machine(self.company, name="Lathe", price=1_200_000_00, salvage=200_000_00,
                             life_years=Decimal(10), purchase_date=today() - timedelta(days=800))
        self.press = machine(self.company, name="Press")
        self.url = reverse("workspace:owner", args=["depreciation"])
        self.client.force_login(self.owner)

    def test_shows_the_machine_with_asset_details_first(self):
        page = self.client.get(self.url)
        self.assertContains(page, "Asset Value History")
        self.assertContains(page, "৳12,00,000")  # original price
        self.assertContains(page, "Rental Price Suggestion")
        self.assertNotContains(page, "coming in Phase")

    def test_a_machine_without_details_asks_for_them_and_saves_them(self):
        page = self.client.get(self.url, {"machine": self.press.pk})
        self.assertContains(page, "to see its depreciation")
        self.assertNotContains(page, "Rental Price Suggestion")
        data = {"machine": self.press.pk, "price": "800000", "salvage": "80000", "life_years": "8",
                "purchase_date": (today() - timedelta(days=400)).isoformat(), "condition": "fair"}
        response = self.client.post(self.url, data)
        self.assertRedirects(response, f"{self.url}?machine={self.press.pk}")
        self.press.refresh_from_db()
        self.assertEqual((self.press.price, self.press.salvage, self.press.life_years, self.press.condition),
                         (800_000_00, 80_000_00, Decimal(8), "fair"))

    def test_checks_the_asset_figures(self):
        data = {"machine": self.press.pk, "price": "1000", "salvage": "2000", "life_years": "0",
                "purchase_date": (today() + timedelta(days=1)).isoformat(), "condition": "good"}
        page = self.client.post(self.url, data)
        self.assertContains(page, "The salvage value cannot be more than the purchase price.")
        self.assertContains(page, "This date cannot be in the future.")
        self.assertContains(page, "Ensure this value is greater than or equal to 0.1.")
        self.press.refresh_from_db()
        self.assertIsNone(self.press.price)

    def test_cannot_change_another_providers_machine(self):
        other = machine(provider("other@example.com", name="Other Works"), name="Theirs")
        data = {"machine": other.pk, "price": "1", "salvage": "0", "life_years": "1",
                "purchase_date": "2020-01-01", "condition": "good"}
        self.assertEqual(self.client.post(self.url, data).status_code, 404)
        self.assertNotContains(self.client.get(self.url, {"machine": other.pk}), "Theirs")

    def test_price_suggestion(self):
        page = self.client.get(self.url, {"machine": self.lathe.pk, "annual_dep": "615000", "annual_maint": "20000",
                                          "rental_days": "150", "power_day": "500", "operator_day": "800",
                                          "margin": "20"})
        self.assertContains(page, "৳6,640")      # daily
        self.assertContains(page, "৳830")        # hourly
        self.assertContains(page, "৳1,72,640")   # monthly
        self.assertContains(page, reverse("machines:edit", args=[self.lathe.pk]))

    def test_empty_and_wrong_role(self):
        Machine.objects.all().delete()
        self.assertContains(self.client.get(self.url), "You have not listed a machine yet")
        self.client.force_login(renter())
        self.assertEqual(self.client.get(self.url).status_code, 403)


class PaymentsTests(RentalTestCase):
    def confirmed(self):
        """A rental with the advance paid by the provider's confirmation."""
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        self.act(self.renter, rental, "accept_agreement", version=1)
        self.act(self.owner, rental, "accept_agreement", version=1)
        advance = rental.payments.get(kind="advance")
        self.act(self.owner, rental, "receive", payment=advance.pk, method="bKash", reference="TX1")
        return rental

    def test_both_companies_see_their_payments(self):
        rental = self.confirmed()
        for user, space in ((self.owner, "owner"), (self.renter, "sme")):
            self.client.force_login(user)
            page = self.client.get(reverse("workspace:" + space, args=["payments"]))
            self.assertContains(page, rental.code)
            self.assertContains(page, "৳30,000")          # paid advance
            self.assertContains(page, "৳45,000")          # due after the work
            self.assertContains(page, "Download receipt")
        self.client.force_login(renter("someone@example.com"))
        self.assertNotContains(self.client.get(reverse("workspace:sme", args=["payments"])), rental.code)

    @override_settings(DEMO_MODE=True)
    def test_paying_from_the_list_comes_back_to_it(self):
        rental = self.confirmed()
        self.act(self.owner, rental, "start")
        self.act(self.owner, rental, "complete")
        balance = rental.payments.get(kind="remaining")
        self.client.force_login(self.renter)
        url = reverse("workspace:sme", args=["payments"])
        self.assertContains(self.client.get(url), "Pay (demo)")
        response = self.client.post(rental.get_absolute_url(), {"action": "pay", "payment": balance.pk,
                                                                "method": "Nagad", "next": url})
        self.assertRedirects(response, url)
        balance.refresh_from_db()
        self.assertEqual((balance.state, balance.method), ("paid", "Nagad"))

    def test_the_provider_confirms_from_the_list(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        self.act(self.renter, rental, "accept_agreement", version=1)
        self.act(self.owner, rental, "accept_agreement", version=1)
        url = reverse("workspace:owner", args=["payments"])
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(url), "Confirm payment received")
        advance = rental.payments.get(kind="advance")
        response = self.client.post(rental.get_absolute_url(), {"action": "receive", "payment": advance.pk,
                                                                "method": "Cash", "reference": "", "next": url})
        self.assertRedirects(response, url)
        rental.refresh_from_db()
        self.assertEqual(rental.status, "confirmed")

    @override_settings(DEMO_MODE=False)
    def test_receipts(self):
        rental = self.confirmed()
        advance, balance = rental.payments.get(kind="advance"), rental.payments.get(kind="remaining")
        url = reverse("finance:receipt", args=[advance.pk])
        self.client.force_login(self.renter)
        response = self.client.get(url)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn(f"MAKRON-receipt-{advance.code}.pdf", response["Content-Disposition"])
        body = response.content.decode("latin-1")
        self.assertIn("PAYMENT RECEIPT", body)
        self.assertNotIn("DEMO PAYMENT", body)
        self.assertIn("MAKRON did not handle the money", body)
        self.assertIn("BDT 30,000", body)
        self.assertContains(self.client.get(rental.get_absolute_url()), url)
        self.assertEqual(self.client.get(reverse("finance:receipt", args=[balance.pk])).status_code, 404)  # not paid
        self.client.force_login(renter("someone@example.com"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(make_user(User.Role.ADMIN, email="boss@example.com"))
        self.assertEqual(self.client.get(url).status_code, 200)

    @override_settings(DEMO_MODE=True)
    def test_demo_receipts_say_no_money_moved(self):
        rental = self.confirmed()
        self.client.force_login(self.owner)
        body = self.client.get(reverse("finance:receipt", args=[rental.payments.get(kind="advance").pk])).content
        self.assertIn(b"DEMO PAYMENT RECEIPT", body)
        self.assertIn(b"No real money was charged", body)


class AgreementsTests(RentalTestCase):
    def test_lists_the_latest_version_and_keeps_old_pdfs(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        terms = {k: "Changed" for k in ("transport", "operator", "maintenance", "damage", "return")}
        self.act(self.owner, rental, "revise", additional="", **terms)
        self.assertEqual(rental.agreement.version, 2)
        for user, space in ((self.owner, "owner"), (self.renter, "sme")):
            self.client.force_login(user)
            page = self.client.get(reverse("workspace:" + space, args=["agreements"]))
            self.assertContains(page, rental.code, count=1)
            self.assertContains(page, "Pending", count=2)
        old = self.client.get(reverse("rentals:pdf", args=[rental.pk]) + "?v=1")
        self.assertIn(b"version 1.", old.content)
        self.assertIn("-v1.pdf", old["Content-Disposition"])
        self.assertIn(b"version 2.", self.client.get(reverse("rentals:pdf", args=[rental.pk])).content)
        self.client.force_login(renter("someone@example.com"))
        self.assertNotContains(self.client.get(reverse("workspace:sme", args=["agreements"])), rental.code)


class AdminTableTests(RentalTestCase):
    def setUp(self):
        super().setUp()
        Machine.objects.filter(pk=self.machine.pk).update(name="<script>x</script> Mill")
        _r, self.rental = self.send()
        self.act(self.owner, self.rental, "accept")
        self.act(self.renter, self.rental, "accept_agreement", version=1)
        self.act(self.owner, self.rental, "accept_agreement", version=1)
        self.admin = make_user(User.Role.ADMIN, email="boss@example.com")

    def data(self, name, **params):
        return self.client.get(reverse("finance:" + name), {"draw": 1, "start": 0, "length": 10, **params}).json()

    def test_payments_and_agreements_tables(self):
        self.client.force_login(self.admin)
        for section in ("payments", "agreements"):
            self.assertNotContains(self.client.get(reverse("workspace:admin", args=[section])), "coming in Phase")
        payments = self.data("payments_data")
        self.assertEqual(payments["recordsTotal"], 2)
        self.assertIn("&lt;script&gt;", payments["data"][0]["machine"])
        self.assertEqual(self.data("payments_data", state="due")["recordsFiltered"], 1)
        agreements = self.data("agreements_data")
        self.assertEqual(agreements["recordsTotal"], 1)
        self.assertIn("?v=1", agreements["data"][0]["pdf"])
        self.assertIn("&lt;script&gt;", agreements["data"][0]["machine"])

    def test_only_administrators(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("finance:payments_data")).status_code, 403)
        self.assertEqual(self.client.get(reverse("finance:agreements_data")).status_code, 403)


class EarningsTests(RentalTestCase):
    def pay(self, amount, days_ago, company=None):
        _r, rental = self.send()
        if company:
            rental.provider = company
            rental.save(update_fields=["provider"])
        at = timezone.make_aware(datetime.combine(today() - timedelta(days=days_ago), time(12)))
        Payment.objects.create(rental=rental, kind="full", amount=amount, due="before_start", state="paid",
                               method="Cash", paid_at=at)

    def test_money_received_in_the_period(self):
        self.pay(1_000_00, 5)
        self.pay(2_000_00, 40)
        self.pay(4_000_00, 200)                                           # before the last 90 days
        self.pay(8_000_00, 5, company=provider("other@example.com", name="Other"))  # someone else's
        MaintenanceRecord.objects.create(machine=self.machine, date=today() - timedelta(days=3), description="Oil",
                                         cost=500_00)
        self.client.force_login(self.owner)
        url = reverse("workspace:owner", args=["earnings"])
        page = self.client.get(url)
        self.assertEqual(page.context["data"]["earnings"], 3_000_00)
        self.assertEqual(page.context["data"]["maintenance"], 500_00)
        self.assertContains(page, "৳3,000")
        self.assertIn(len(page.context["data"]["monthly"]), (3, 4))
        longer = self.client.get(url, {"start": (today() - timedelta(days=365)).isoformat(),
                                       "end": today().isoformat()})
        self.assertEqual(longer.context["data"]["earnings"], 7_000_00)

    def test_a_bad_period_falls_back_to_the_last_90_days(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse("workspace:owner", args=["earnings"]),
                               {"start": today().isoformat(), "end": (today() - timedelta(days=5)).isoformat()})
        self.assertContains(page, "Choose a valid date range")
        self.assertEqual(page.context["data"]["start"], today() - timedelta(days=89))

    def test_renters_have_no_earnings_page(self):
        self.client.force_login(self.renter)
        self.assertEqual(self.client.get("/sme/earnings/").status_code, 404)
