from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.analytics import stats
from apps.companies.models import Event as CompanyEvent
from apps.machines.models import Block, Machine
from apps.machines.tests.helpers import machine, provider, today
from apps.partnerships.models import Proposal
from apps.rentals.models import Rental
from apps.rentals.tests.test_rentals import RentalTestCase, renter

S = Rental.Status


def book(m, company, start, end, status, total=100_00):
    """A fixed rental straight into the database, in any status."""
    return Rental.objects.create(
        machine=m, renter=company, provider=m.company, start=start, end=end, mode="onsite", location="Dhaka",
        usage="Parts", business="Buyer Foods", contact="Buyer", phone="01812345678", unit="day",
        units=(end - start).days + 1, rate=100, total=total, status=status)


def ago(days):
    return today() - timedelta(days=days)


class MathTests(TestCase):
    """The prototype's numbers (makron/web/src/demo/server.ts: utilization, analytics, impact)."""

    def setUp(self):
        self.company = provider()
        self.buyer = renter().company
        self.a = machine(self.company, name="Lathe (6 m bed)")
        self.b = machine(self.company, name="Press")

    def test_rounding_matches_javascript(self):
        self.assertEqual(stats.rounded(14, 90), 16)                        # 15.56 %
        self.assertEqual(stats.rounded(1, 200), 1)                         # 0.5 % rounds up
        self.assertEqual(stats.rounded(2, 7, tenths=True), 286)            # 28.57 %
        self.assertEqual(stats.rounded(16, 2, scale=1), 8)
        self.assertEqual(stats.rounded(5, 0), 0)
        self.assertEqual((stats.tenths(353), stats.tenths(400), stats.tenths(0)), ("35.3", "40", "0"))

    def test_utilization_counts_booked_days_in_the_last_90_days(self):
        book(self.a, self.buyer, ago(20), ago(12), S.COMPLETED)            # 9 days
        book(self.a, self.buyer, ago(95), ago(85), S.COMPLETED)            # 5 of its days are in the window
        book(self.a, self.buyer, ago(40), ago(10), S.PENDING)              # not booked yet
        book(self.a, self.buyer, today() + timedelta(days=2), today() + timedelta(days=4), S.CONFIRMED)  # future
        gone = machine(self.company, name="Old", is_removed=True)
        book(gone, self.buyer, ago(30), ago(1), S.COMPLETED)
        rows = {r["machine"].name: r for r in stats.utilization(self.company)}
        self.assertEqual(set(rows), {"Lathe (6 m bed)", "Press"})
        self.assertEqual((rows["Lathe (6 m bed)"]["util"], rows["Lathe (6 m bed)"]["idle"]), (16, 84))
        self.assertEqual((rows["Press"]["util"], rows["Press"]["idle"]), (0, 100))

    def test_analytics_leaves_blocked_days_out_of_the_available_time(self):
        book(self.a, self.buyer, ago(3), today() + timedelta(days=3), S.ACTIVE)   # 4 days in the period
        Block.objects.create(machine=self.b, start=ago(9), end=ago(5))             # 5 days, 2 of them booked
        book(self.b, self.buyer, ago(6), ago(5), S.COMPLETED)
        data = stats.analytics(self.company, ago(9), today())
        self.assertEqual((data["machines"], data["rented"], data["available"]), (2, 1, 1))
        self.assertEqual((data["booked_hours"], data["idle_hours"], data["utilization"]), (48, 88, "35.3"))
        self.assertEqual([(r["machine"].name, r["label"]) for r in data["per_machine"]],
                         [("Lathe (6 m bed)", "40"), ("Press", "28.6")])
        self.assertEqual(data["per_machine"][0]["width"], 100)

    def test_platform_statistics(self):
        machine(self.company, name="Waiting", status=Machine.Status.PENDING)
        machine(self.company, name="Removed", is_removed=True)
        book(self.a, self.buyer, ago(10), ago(8), S.COMPLETED, total=3_000_00)
        book(self.a, self.buyer, ago(5), ago(4), S.COMPLETED, total=2_000_00)
        book(self.b, self.buyer, ago(2), ago(1), S.REJECTED, total=9_000_00)
        data = stats.impact()
        self.assertEqual(data, {"factories": 1, "verified": 2, "machines": 2, "completed": 2, "businesses": 1,
                                "hours": 40, "value": 5_000_00, "utilized": "2.8"})

    def test_stage_counts_and_column_scale(self):
        for status in (S.PENDING, S.UNDER_REVIEW, S.NEGOTIATION, S.CONFIRMED, S.COMPLETED, S.CANCELLED):
            book(self.a, self.buyer, ago(3), ago(2), status)
        groups = stats.stage_groups(Rental.objects.all(), Proposal.objects.none())
        self.assertEqual([g["values"] for g in groups], [[2, 0], [1, 0], [1, 0], [1, 0], [1, 0]])
        chart = stats.columns([{"label": "x", "values": [5, 1]}])
        self.assertEqual([t["value"] for t in chart["ticks"]], [0, 2, 4, 6])
        self.assertEqual([b["height"] for b in chart["groups"][0]["bars"]], [83.33, 16.67])


class UtilizationPageTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.owner = self.company.user
        self.mill = machine(self.company, name="Mill", min_days=1, max_days=30)
        self.url = reverse("workspace:owner", args=["utilization"])
        self.client.force_login(self.owner)

    def post(self, m, **data):
        fields = {"availability": "available", "rate": "15000", "min_days": "1"} | data
        return self.client.post(self.url, {"machine": m.pk, **{f"m{m.pk}-{k}": v for k, v in fields.items()}})

    def test_page(self):
        page = self.client.get(self.url)
        self.assertContains(page, "Machine-by-machine utilization")
        self.assertContains(page, "Utilization interpretation")
        self.assertContains(page, "no live machine monitoring is connected")
        self.assertContains(page, 'id="dlg-terms-%d"' % self.mill.pk)
        self.assertContains(page, "dataTables.min.js")   # the breakdown table scrolls inside its card
        self.assertContains(page, "js/charts.js")
        self.assertNotContains(page, "coming in Phase")

    def test_adjust_terms(self):
        response = self.post(self.mill, availability="limited", rate="12000", min_days="3", partner_on="on",
                             share_pct="30")
        self.assertRedirects(response, self.url)
        self.mill.refresh_from_db()
        self.assertEqual((self.mill.availability, self.mill.rate, self.mill.min_days, self.mill.partner_on,
                          self.mill.share_pct, self.mill.share_model),
                         ("limited", 1_200_000, 3, True, Decimal(30), "either"))
        self.assertIsNotNone(self.mill.terms_updated_at)
        self.assertIn("Rental terms adjusted", [a["title"] for a in stats.activity(self.owner)])
        self.post(self.mill)                                                 # partnership off again
        self.mill.refresh_from_db()
        self.assertEqual((self.mill.partner_on, self.mill.share_pct, self.mill.share_model), (False, None, ""))

    def test_checks_the_terms_and_reopens_the_dialog(self):
        page = self.post(self.mill, min_days="40", partner_on="on", share_pct="100")
        self.assertContains(page, "Minimum duration cannot exceed maximum duration.")
        self.assertContains(page, "Owner share must be between 0 and 100%.")
        self.assertContains(page, 'id="dlg-terms-%d" aria-labelledby="dlg-terms-%d-title" data-open' % (self.mill.pk,
                                                                                                         self.mill.pk))
        self.mill.refresh_from_db()
        self.assertEqual(self.mill.min_days, 1)

    def test_a_partnership_only_machine_cannot_turn_both_off(self):
        only = machine(self.company, name="Partner press", fixed_on=False, rate=None, partner_on=True,
                       share_pct=Decimal(25), share_model="either")
        page = self.post(only, partner_on="")
        self.assertContains(page, "Enable fixed rental, production partnership or both.")

    def test_bangla_text_with_a_percent_sign(self):
        # {% translate "...100%..." %} looks up "100%%": build_bn writes that key too.
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "bn"
        page = self.client.get(self.url)
        self.assertContains(page, "প্রতিটি বার গত ৯০ দিনে মেশিনের সময়ের ১০০%, বুকিং থেকে হিসাব করা।")
        self.assertNotContains(page, "Share of available time (%)")

    def test_only_the_owner_can_change_a_machine(self):
        other = machine(provider("other@example.com", name="Other"), name="Theirs")
        self.assertEqual(self.post(other).status_code, 404)
        self.client.force_login(renter())
        self.assertEqual(self.client.get(self.url).status_code, 403)


class AnalyticsPageTests(TestCase):
    def setUp(self):
        self.company = provider()
        self.client.force_login(self.company.user)
        self.url = reverse("workspace:owner", args=["analytics"])

    def test_period(self):
        machine(self.company)
        page = self.client.get(self.url)
        self.assertContains(page, "Utilization by machine (%)")
        self.assertContains(page, "Assumes 8 hours per day")
        self.assertEqual(page.context["data"]["idle_hours"], 90 * 8)
        page = self.client.get(self.url, {"start": ago(9).isoformat(), "end": today().isoformat()})
        self.assertEqual(page.context["data"]["idle_hours"], 10 * 8)
        page = self.client.get(self.url, {"start": today().isoformat(), "end": ago(9).isoformat()})
        self.assertContains(page, "Choose a valid date range")
        self.assertEqual(page.context["data"]["idle_hours"], 90 * 8)       # falls back to the last 90 days


class DashboardTests(RentalTestCase):
    def test_provider_overview(self):
        self.send()
        CompanyEvent.objects.create(company=self.company, status="verified")
        self.client.force_login(self.owner)
        page = self.client.get(reverse("workspace:owner", args=["overview"]))
        for text in ("Total Listed Equipment", "Equipment portfolio", "Rental and partnership activity",
                     "Asset utilization preview", "Recent activity", "New rental request submitted",
                     "New machine listed", "Verification status changed"):
            self.assertContains(page, text)
        self.assertEqual(page.context["dash"]["columns"]["groups"][0]["values"], [1, 0])

    def test_renter_overview(self):
        self.send()
        self.renter.saved_machines.create(machine=self.machine)
        page = self.client.get(reverse("workspace:sme", args=["overview"]))
        for text in ("Find Equipment", "Saved Equipment", "Request Status Overview", "Partnership Overview",
                     "Recent Activity", "New rental request submitted", self.machine.name):
            self.assertContains(page, text)
        self.assertNotContains(page, "Machines you might need")

    def test_platform_statistics_pages(self):
        for url in (reverse("analytics:impact"), reverse("core:home")):
            page = self.client.get(url)
            self.assertContains(page, "Idle Capacity Utilized")
            self.assertContains(page, "Economic Value Generated")
        self.assertContains(self.client.get(reverse("analytics:impact")), "No environmental or carbon figures")
        self.client.force_login(make_user(User.Role.ADMIN, email="boss@example.com"))
        page = self.client.get(reverse("workspace:admin", args=["analytics"]))
        self.assertContains(page, "Registered Factories")
        self.assertNotContains(page, "coming in Phase")
