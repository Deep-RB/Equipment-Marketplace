from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.companies.models import Company
from apps.content.models import SiteSettings
from apps.machines.models import Block, Machine
from apps.machines.tests.helpers import category, machine, provider, today
from apps.rentals import services
from apps.rentals.models import Agreement, Payment, Rental

S = Rental.Status


def renter(email="buyer@example.com", status=Company.Status.VERIFIED):
    user = make_user(User.Role.RENTER, email=email)
    Company.objects.create(user=user, name="Buyer Foods", reg_no=f"R-{user.pk}", status=status,
                           industry_id=category().industry_id, caab_applicable="no",
                           address="Road 2", district="Dhaka", contact="Buyer", phone="01812345678", email=email)
    return user


def form(start, end, **extra):
    return {"start": start.isoformat(), "end": end.isoformat(), "mode": "onsite", "location": "Tongi",
            "business": "Buyer Foods", "contact": "Buyer", "phone": "01812345678",
            "usage": "Mill aluminium brackets", "notes": "", **extra}


class RentalTestCase(TestCase):
    def setUp(self):
        self.company = provider()
        self.owner = self.company.user
        self.machine = machine(self.company, min_days=1, max_days=30)   # ৳15,000 a day, on-site
        self.renter = renter()
        self.start = today() + timedelta(days=3)
        self.end = self.start + timedelta(days=4)                        # 5 days

    def send(self, **extra):
        self.client.force_login(self.renter)
        response = self.client.post(reverse("rentals:rent", args=[self.machine.pk]), {**form(self.start, self.end), **extra})
        return response, Rental.objects.order_by("-id").first()

    def act(self, user, rental, action, **data):
        self.client.force_login(user)
        response = self.client.post(reverse("rentals:detail", args=[rental.pk]), {"action": action, **data})
        rental.refresh_from_db()
        return response


class RequestFormTests(RentalTestCase):
    def test_renter_sends_a_request_and_the_server_prices_it(self):
        page = self.client.get(reverse("rentals:rent", args=[self.machine.pk]))
        self.assertRedirects(page, f"{reverse('accounts:login')}?next={reverse('rentals:rent', args=[self.machine.pk])}",
                             fetch_redirect_response=False)
        response, rental = self.send()
        self.assertRedirects(response, reverse("rentals:sent", args=[rental.pk]))
        self.assertEqual((rental.status, rental.unit, rental.units, rental.total), (S.PENDING, "day", 5, 7_500_000))
        self.assertEqual((rental.renter, rental.provider), (self.renter.company, self.company))
        self.assertEqual(list(rental.events.values_list("status", flat=True)), [S.PENDING])
        self.assertEqual(mail.outbox[-1].to, [self.owner.email])
        self.assertContains(self.client.get(reverse("rentals:sent", args=[rental.pk])), rental.code)

    def test_hourly_and_monthly_prices(self):
        self.assertEqual(services.charge(Machine(rate=100_00, rate_unit="hour"), self.start, self.end)[3], 100_00 * 8 * 5)
        self.assertEqual(services.charge(Machine(rate=3_000_00, rate_unit="month"), self.start,
                                         self.start + timedelta(days=30))[3], 3_000_00 * 2)

    def test_dates_and_duration_are_checked(self):
        response, rental = self.send(start=(today() - timedelta(days=1)).isoformat())
        self.assertIsNone(rental)
        self.assertContains(response, "Start date cannot be in the past.")
        response, rental = self.send(end=(self.start + timedelta(days=40)).isoformat())
        self.assertIsNone(rental)
        self.assertContains(response, "Rental duration must be between")
        response, rental = self.send(phone="12")
        self.assertContains(response, "Enter a valid phone number")

    def test_booked_or_blocked_dates_are_refused(self):
        Block.objects.create(machine=self.machine, start=self.start, end=self.start)
        response, rental = self.send()
        self.assertIsNone(rental)
        self.assertContains(response, "The machine is not available on these dates.")

    def test_only_renters_and_only_fixed_rental_machines(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse("rentals:rent", args=[self.machine.pk]))
        self.assertContains(page, "Only renter accounts can send rental requests.")
        Machine.objects.filter(pk=self.machine.pk).update(fixed_on=False, partner_on=True, share_pct=30, share_model="profit")
        response, rental = self.send()
        self.assertIsNone(rental)
        self.assertContains(response, "offered only as a production partnership")

    def test_machine_page_links_to_the_form(self):
        self.client.force_login(self.renter)
        page = self.client.get(reverse("machines:detail", args=[self.machine.pk]))
        self.assertContains(page, reverse("rentals:rent", args=[self.machine.pk]))
        self.assertNotContains(page, "arrives in Phase 5")


class WorkflowTests(RentalTestCase):
    def test_the_whole_fixed_rental(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "review")
        self.assertEqual(rental.status, S.UNDER_REVIEW)
        self.act(self.owner, rental, "accept")
        self.assertEqual(rental.status, S.APPROVED)
        agreement = rental.agreement
        self.assertEqual((agreement.version, agreement.terms["total"], agreement.terms["advance"]), (1, 7_500_000, 3_000_000))
        self.assertIn("No refund is automatic", agreement.terms["cancellation"])

        self.act(self.renter, rental, "accept_agreement", version=1)
        self.assertEqual(rental.status, S.APPROVED)
        self.act(self.owner, rental, "accept_agreement", version=1)
        self.assertEqual(rental.status, S.PAYMENT_PENDING)
        advance, remaining = rental.payments.order_by("id")
        self.assertEqual((advance.amount, advance.state, remaining.amount, remaining.state),
                         (3_000_000, "due", 4_500_000, "scheduled"))

        self.act(self.owner, rental, "start")
        self.assertEqual(rental.status, S.PAYMENT_PENDING)  # the advance is not paid yet
        self.act(self.owner, rental, "receive", payment=advance.pk, method="bKash", reference="TX1")
        self.assertEqual(rental.status, S.CONFIRMED)
        advance.refresh_from_db()
        self.assertEqual((advance.state, advance.method, advance.reference, advance.recorded_by),
                         ("paid", "bKash", "TX1", self.owner))

        self.act(self.owner, rental, "start")
        self.assertEqual(rental.status, S.ACTIVE)
        self.act(self.owner, rental, "complete")
        self.assertEqual(rental.status, S.COMPLETED)
        remaining.refresh_from_db()
        self.assertEqual(remaining.state, "due")
        self.assertEqual(list(rental.events.values_list("status", flat=True)),
                         [S.PENDING, S.UNDER_REVIEW, S.APPROVED, S.PAYMENT_PENDING, S.CONFIRMED, S.ACTIVE, S.COMPLETED])

    def test_off_site_rentals_are_paid_in_full_first(self):
        Machine.objects.filter(pk=self.machine.pk).update(mode="both")
        _r, rental = self.send(mode="offsite")
        self.act(self.owner, rental, "accept")
        self.act(self.renter, rental, "accept_agreement", version=1)
        self.act(self.owner, rental, "accept_agreement", version=1)
        self.assertEqual(list(rental.payments.values_list("kind", "amount", "due")), [("full", 7_500_000, "before_start")])

    @override_settings(DEMO_MODE=True)
    def test_renter_records_a_demo_payment(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        self.act(self.renter, rental, "accept_agreement", version=1)
        self.act(self.owner, rental, "accept_agreement", version=1)
        advance = rental.payments.get(kind="advance")
        self.act(self.renter, rental, "pay", payment=advance.pk, method="Nagad")
        advance.refresh_from_db()
        self.assertEqual(rental.status, S.CONFIRMED)
        self.assertTrue(advance.reference.startswith("DEMO-"))

    @override_settings(DEMO_MODE=False)
    def test_without_demo_mode_only_the_provider_records_payments(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        self.act(self.renter, rental, "accept_agreement", version=1)
        self.act(self.owner, rental, "accept_agreement", version=1)
        advance = rental.payments.get(kind="advance")
        self.act(self.renter, rental, "pay", payment=advance.pk)
        advance.refresh_from_db()
        self.assertEqual(advance.state, "due")

    def test_negotiation(self):
        _r, rental = self.send()
        new_start, new_end = self.start + timedelta(days=1), self.start + timedelta(days=2)
        self.act(self.owner, rental, "propose", start=new_start.isoformat(), end=new_end.isoformat(), total="20000", note="Two days")
        self.assertEqual((rental.status, rental.proposal["total"]), (S.NEGOTIATION, 2_000_000))
        self.act(self.owner, rental, "accept")                    # must wait for the renter
        self.assertEqual(rental.status, S.NEGOTIATION)
        self.act(self.renter, rental, "reject_proposal")
        self.assertEqual((rental.status, rental.proposal), (S.UNDER_REVIEW, None))
        self.act(self.owner, rental, "propose", start=new_start.isoformat(), end=new_end.isoformat(), total="20000")
        self.act(self.renter, rental, "accept_proposal")
        self.assertEqual((rental.status, rental.start, rental.end, rental.total, rental.unit),
                         (S.APPROVED, new_start, new_end, 2_000_000, "agreed"))
        self.assertEqual(rental.agreement.terms["total"], 2_000_000)

    def test_clarification_and_messages(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "clarify", body="Which alloy?")
        self.assertEqual(rental.status, S.NEGOTIATION)
        self.act(self.renter, rental, "message", body="6061")
        self.assertEqual(list(rental.messages.values_list("body", flat=True)), ["Which alloy?", "6061"])
        self.assertContains(self.client.get(rental.get_absolute_url()), "6061")

    def test_revising_terms_needs_acceptance_again(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        self.act(self.renter, rental, "accept_agreement", version=1)
        terms = rental.agreement.terms
        self.act(self.owner, rental, "revise", transport="Renter collects", operator=terms["operator"],
                 maintenance=terms["maintenance"], damage=terms["damage"], **{"return": terms["return"]}, additional="")
        agreement = rental.agreement
        self.assertEqual((agreement.version, agreement.terms["transport"], agreement.renter_at), (2, "Renter collects", None))
        self.act(self.owner, rental, "accept_agreement", version=1)    # an old version
        self.assertFalse(Agreement.objects.get(rental=rental, version=2).provider_at)

    def test_unverified_companies_cannot_accept_the_agreement(self):
        Company.objects.filter(pk=self.renter.company.pk).update(status=Company.Status.PENDING)
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        page = self.client.get(rental.get_absolute_url())
        self.assertContains(page, "The other company is not verified yet")
        self.act(self.renter, rental, "accept_agreement", version=1)
        self.assertIsNone(rental.agreement.renter_at)

    def test_reject_needs_a_reason(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "reject", note=" ")
        self.assertEqual(rental.status, S.PENDING)
        self.act(self.owner, rental, "reject", note="Booked for our own order")
        self.assertEqual(rental.status, S.REJECTED)
        self.assertEqual(rental.events.last().note, "Booked for our own order")

    def test_renter_cannot_act_for_the_provider(self):
        _r, rental = self.send()
        response = self.act(self.renter, rental, "accept")
        self.assertEqual(rental.status, S.PENDING)
        self.assertContains(self.client.get(rental.get_absolute_url()), "Rental details")
        self.assertEqual(response.status_code, 302)

    def test_strangers_get_404(self):
        _r, rental = self.send()
        self.client.force_login(renter("other@example.com"))
        self.assertEqual(self.client.get(rental.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(reverse("rentals:pdf", args=[rental.pk])).status_code, 404)
        self.client.force_login(make_user(User.Role.ADMIN, email="boss@example.com"))
        self.assertEqual(self.client.get(rental.get_absolute_url()).status_code, 200)


class CancelAndBookingTests(RentalTestCase):
    def confirmed(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        self.act(self.renter, rental, "accept_agreement", version=1)
        self.act(self.owner, rental, "accept_agreement", version=1)
        self.act(self.owner, rental, "receive", payment=rental.payments.get(kind="advance").pk, method="Cash")
        return rental

    def test_cancel_before_payment(self):
        _r, rental = self.send()
        self.act(self.renter, rental, "cancel", reason="Order fell through")
        self.assertEqual(rental.status, S.CANCELLED)

    def test_after_payment_only_an_administrator_cancels(self):
        rental = self.confirmed()
        self.assertEqual(rental.status, S.CONFIRMED)
        self.act(self.renter, rental, "cancel", reason="Changed plans")
        self.assertEqual(rental.status, S.CONFIRMED)
        self.act(make_user(User.Role.ADMIN, email="boss@example.com"), rental, "cancel", reason="Agreed by both")
        self.assertEqual(rental.status, S.CANCELLED)
        self.assertEqual(rental.payments.get(kind="remaining").state, "void")
        self.assertEqual(rental.payments.get(kind="advance").state, "paid")

    def test_a_confirmed_rental_books_the_machine(self):
        rental = self.confirmed()
        self.assertTrue(services.busy(self.machine, self.start, self.start))
        _r, second = self.send()
        self.assertEqual(second, rental)  # refused: no new request
        events = self.client.get(reverse("machines:detail", args=[self.machine.pk])).context["events"]
        self.assertIn("ev-reserved", [e["classNames"][0] for e in events])
        self.client.force_login(self.owner)
        response = self.client.post(reverse("machines:calendar", args=[self.machine.pk]),
                                    {"action": "block", "block-start": self.start.isoformat(),
                                     "block-end": self.end.isoformat(), "block-reason": "personal"})
        self.assertContains(response, "These dates already have a booking or block.")
        self.assertFalse(Block.objects.filter(machine=self.machine).exists())

    def test_a_listing_with_a_live_rental_cannot_be_removed(self):
        rental = self.confirmed()
        self.client.force_login(self.owner)
        self.client.post(reverse("workspace:owner", args=["equipment"]), {"machine": self.machine.pk, "action": "remove"})
        self.machine.refresh_from_db()
        self.assertFalse(self.machine.is_removed)

    def test_removing_a_listing_declines_open_requests(self):
        _r, rental = self.send()
        self.client.force_login(self.owner)
        self.client.post(reverse("workspace:owner", args=["equipment"]), {"machine": self.machine.pk, "action": "remove"})
        rental.refresh_from_db()
        self.assertEqual(rental.status, S.REJECTED)


class ListAndPdfTests(RentalTestCase):
    def test_lists(self):
        _r, rental = self.send()
        self.client.force_login(self.owner)
        page = self.client.get("/owner/requests/")
        self.assertContains(page, rental.code)
        self.assertContains(page, 'id="dlg-rental-negotiate"')
        self.assertNotContains(self.client.get("/owner/requests/?f=completed"), rental.code)
        self.client.force_login(self.renter)
        self.assertContains(self.client.get("/sme/requests/"), rental.code)
        self.assertNotContains(self.client.get("/sme/requests/?status=completed"), rental.code)
        self.assertEqual(self.client.get("/sme/active/").status_code, 200)
        admin = make_user(User.Role.ADMIN, email="boss@example.com")
        self.client.force_login(admin)
        self.assertEqual(self.client.get("/admin/requests/").status_code, 200)
        body = self.client.get(reverse("rentals:data"), {"draw": "1", "start": "0", "length": "10",
                                                         "order[0][column]": "0", "order[0][dir]": "desc",
                                                         "columns[0][data]": "request"}).json()
        self.assertEqual(body["recordsTotal"], 1)
        self.assertIn(rental.code, body["data"][0]["request"])

    def test_negotiate_from_the_list_returns_to_it(self):
        _r, rental = self.send()
        response = self.act(self.owner, rental, "propose", start=self.start.isoformat(), end=self.end.isoformat(),
                            total="60000", next="/owner/requests/?f=open")
        self.assertRedirects(response, "/owner/requests/?f=open", fetch_redirect_response=False)
        self.assertEqual(rental.status, S.NEGOTIATION)

    def test_agreement_pdf(self):
        _r, rental = self.send()
        self.act(self.owner, rental, "accept")
        response = self.client.get(reverse("rentals:pdf", args=[rental.pk]))
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-1.4"))
        self.assertIn(b"Machine Rental Agreement", response.content)
        self.assertIn(b"BDT 75,000", response.content)
