from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.companies.models import Company
from apps.machines.models import Machine
from apps.machines.tests.helpers import machine, provider, today
from apps.partnerships.models import Proposal, share_of
from apps.rentals import pdf
from apps.rentals.models import Payment, Rental
from apps.rentals.tests.test_rentals import renter

S, R = Proposal.Status, Rental.Status


def figures(start, end, **extra):
    return {"business": "Buyer Foods", "contact": "Buyer", "phone": "01812345678", "location": "Savar",
            "project": "Pump shafts", "product": "Steel shafts", "description": "A pilot batch.", "quantity": "500",
            "unit": "pieces", "duration": "2 weeks", "start": start.isoformat(), "end": end.isoformat(),
            "model": "profit", "pct": "25", "revenue": "100000", "raw": "30000", "labour": "10000", "power": "",
            "other": "", **extra}


class PartnershipTestCase(TestCase):
    def setUp(self):
        self.company = provider()
        self.owner = self.company.user
        self.machine = machine(self.company, partner_on=True, share_model="either", share_pct=Decimal("25"))
        self.renter = renter()
        self.start = today() + timedelta(days=5)
        self.end = self.start + timedelta(days=13)

    def propose(self, **extra):
        self.client.force_login(self.renter)
        response = self.client.post(reverse("partnerships:propose", args=[self.machine.pk]),
                                    {**figures(self.start, self.end), **extra})
        return response, Proposal.objects.order_by("-id").first()

    def act(self, user, proposal, action, **data):
        self.client.force_login(user)
        response = self.client.post(reverse("partnerships:detail", args=[proposal.pk]), {"action": action, **data})
        proposal.refresh_from_db()
        return response

    def rental_act(self, user, rental, action, **data):
        self.client.force_login(user)
        response = self.client.post(reverse("rentals:detail", args=[rental.pk]), {"action": action, **data})
        rental.refresh_from_db()
        return response


class ProposalFormTests(PartnershipTestCase):
    def test_renter_proposes_and_the_owner_is_told(self):
        page = self.client.get(reverse("machines:detail", args=[self.machine.pk]))
        self.assertNotContains(page, reverse("partnerships:propose", args=[self.machine.pk]))  # logged out
        self.client.force_login(self.renter)
        page = self.client.get(reverse("machines:detail", args=[self.machine.pk]))
        self.assertContains(page, reverse("partnerships:propose", args=[self.machine.pk]))
        self.assertContains(self.client.get(reverse("partnerships:propose", args=[self.machine.pk])), "Live calculation")
        response, p = self.propose()
        self.assertRedirects(response, reverse("partnerships:sent", args=[p.pk]))
        self.assertEqual((p.status, p.revenue, p.costs, p.profit, p.owner_share, p.renter_share),
                         (S.PENDING_REVIEW, 10_000_000, 4_000_000, 6_000_000, 1_500_000, 4_500_000))
        self.assertEqual((p.renter, p.provider, p.code[:4]), (self.renter.company, self.company, "PRP-"))
        self.assertEqual(mail.outbox[-1].to, [self.owner.email])
        self.assertContains(self.client.get(reverse("partnerships:sent", args=[p.pk])), p.code)

    def test_revenue_share_ignores_costs_and_shares_round_like_the_prototype(self):
        _response, p = self.propose(model="revenue", pct="12.5")
        self.assertEqual(p.owner_share, 1_250_000)
        self.assertEqual(share_of(333, Decimal("33.33")), 111)

    def test_figures_are_checked(self):
        response, p = self.propose(raw="100000")
        self.assertIsNone(p)
        self.assertContains(response, "no profit to share")
        for pct in ("0", "100"):
            response, p = self.propose(pct=pct)
            self.assertIsNone(p)
            self.assertContains(response, "Owner share must be between 0 and 100%.")
        response, p = self.propose(start=(today() - timedelta(days=1)).isoformat())
        self.assertContains(response, "Start date cannot be in the past.")
        response, p = self.propose(quantity="0")
        self.assertIsNone(p)

    def test_owner_model_is_respected(self):
        self.machine.share_model = "revenue"
        self.machine.save()
        response, p = self.propose(model="profit")
        self.assertIsNone(p)
        self.assertContains(response, "This owner accepts revenue share only.")
        _response, p = self.propose(model="revenue")
        self.assertEqual(p.model, "revenue")

    def test_who_may_propose(self):
        self.machine.partner_on = False
        self.machine.save()
        self.client.force_login(self.renter)
        page = self.client.get(reverse("partnerships:propose", args=[self.machine.pk]))
        self.assertContains(page, "The owner has not opened this machine for production partnerships.")
        self.machine.partner_on = True
        self.machine.save()
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("partnerships:propose", args=[self.machine.pk])),
                            "Only renter accounts can submit proposals.")
        self.assertFalse(Proposal.objects.exists())


class DecisionTests(PartnershipTestCase):
    def test_review_negotiate_revise_and_accept(self):
        _response, p = self.propose(pct="20")
        self.act(self.renter, p, "review")                            # not the renter's to do
        self.assertEqual(p.status, S.PENDING_REVIEW)
        self.act(self.owner, p, "review")
        self.assertEqual(p.status, S.UNDER_REVIEW)
        self.act(self.owner, p, "negotiate")                          # a note is required
        self.assertEqual(p.status, S.UNDER_REVIEW)
        self.act(self.owner, p, "negotiate", note="Could you go to 30%?")
        self.assertEqual((p.status, p.note), (S.NEGOTIATION, "Could you go to 30%?"))
        page = self.client.get(p.get_absolute_url())
        self.assertNotContains(page, "Send revised proposal")
        self.client.force_login(self.renter)
        page = self.client.get(p.get_absolute_url())
        self.assertContains(page, "Send revised proposal")
        self.assertContains(page, 'name="pct" value="20"')  # not "2E+1"
        self.act(self.renter, p, "revise", pct="30", revenue="100000", raw="30000", labour="10000", power="0",
                 other="0", start=self.start.isoformat(), end=self.end.isoformat(), note="30% it is")
        self.assertEqual((p.status, p.pct, p.owner_share), (S.PENDING_REVIEW, Decimal("30"), 1_800_000))
        self.act(self.owner, p, "accept")
        self.assertEqual(p.status, S.APPROVED)
        rental = p.rental
        self.assertEqual((rental.kind, rental.status, rental.total, rental.share_model, rental.share_pct),
                         (Rental.Kind.PARTNERSHIP, R.APPROVED, 0, "profit", Decimal("30")))
        terms = rental.agreement.terms
        self.assertEqual((terms["kind"], terms["share_pct"], terms["proposal"], terms["estimate_share"]),
                         ("partnership", "30", p.code, 1_800_000))
        self.assertEqual(list(p.events.values_list("status", flat=True)),
                         [S.PENDING_REVIEW, S.UNDER_REVIEW, S.NEGOTIATION, S.PENDING_REVIEW, S.APPROVED])

    def test_reject_and_withdraw_close_the_proposal(self):
        _response, p = self.propose()
        self.act(self.owner, p, "reject", note="Booked that month")
        self.assertEqual(p.status, S.REJECTED)
        self.act(self.owner, p, "accept")
        self.assertEqual(p.status, S.REJECTED)
        _response, p = self.propose()
        self.act(self.owner, p, "withdraw")
        self.assertEqual(p.status, S.PENDING_REVIEW)
        self.act(self.renter, p, "withdraw")
        self.assertEqual(p.status, S.WITHDRAWN)

    def test_strangers_cannot_open_a_proposal(self):
        _response, p = self.propose()
        stranger = renter("other@example.com")
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(p.get_absolute_url()).status_code, 404)

    def test_accept_refuses_booked_dates(self):
        _response, p = self.propose()
        Rental.objects.create(machine=self.machine, renter=self.renter.company, provider=self.company,
                              start=self.start, end=self.start, mode="onsite", location="x", usage="x",
                              business="x", contact="x", phone="1234567", unit="day", units=1, rate=1, total=1,
                              status=R.CONFIRMED)
        self.act(self.owner, p, "accept")
        self.assertEqual(p.status, S.PENDING_REVIEW)


class PartnershipRentalTests(PartnershipTestCase):
    def accepted(self, **extra):
        _response, p = self.propose(**extra)
        self.act(self.owner, p, "accept")
        rental = p.rental
        version = rental.agreement.version
        self.rental_act(self.owner, rental, "accept_agreement", version=version)
        self.rental_act(self.renter, rental, "accept_agreement", version=version)
        return p, rental

    def test_no_advance_then_report_and_owners_share(self):
        p, rental = self.accepted()
        self.assertEqual(rental.status, R.CONFIRMED)                   # no payment step
        self.assertFalse(rental.payments.exists())
        self.rental_act(self.owner, rental, "start")
        self.rental_act(self.owner, rental, "complete")
        p.refresh_from_db()
        self.assertEqual((rental.status, p.status), (R.COMPLETED, S.COMPLETED))
        self.rental_act(self.owner, rental, "report", amount="80000")  # the renter reports
        self.assertIsNone(rental.report)
        self.rental_act(self.renter, rental, "report", amount="80000", note="480 shafts")
        self.assertEqual(rental.report["amount"], 8_000_000)
        self.rental_act(self.owner, rental, "correct_report", note="Labour was lower")
        self.assertIsNone(rental.report)
        self.assertEqual(rental.messages.last().body, "Labour was lower")
        self.rental_act(self.renter, rental, "report", amount="84000.50")
        self.rental_act(self.owner, rental, "confirm_report")
        share = rental.payments.get()
        self.assertEqual((share.kind, share.amount, share.state), (Payment.Kind.SHARE, 2_100_013, Payment.State.DUE))
        self.assertEqual(rental.total, 2_100_013)
        self.rental_act(self.renter, rental, "report", amount="1")     # settled: no more changes
        self.assertEqual(rental.report["amount"], 8_400_050)
        self.rental_act(self.owner, rental, "receive", payment=share.pk, method="bKash", reference="TX1")
        share.refresh_from_db()
        self.assertEqual(share.state, Payment.State.PAID)
        page = self.client.get(rental.get_absolute_url())
        self.assertContains(page, "Production report")
        self.assertContains(page, p.code)

    def test_cancelling_the_rental_cancels_the_partnership(self):
        _response, p = self.propose()
        self.act(self.owner, p, "accept")
        self.rental_act(self.renter, p.rental, "cancel", reason="Order fell through")
        p.refresh_from_db()
        self.assertEqual(p.status, S.CANCELLED)

    def test_partnership_pdf_and_page(self):
        p, rental = self.accepted(model="revenue")
        document = pdf.agreement(rental, rental.agreement)
        self.assertTrue(document.startswith(b"%PDF"))
        self.assertIn(b"Production Partnership Agreement", document)
        self.client.force_login(self.renter)
        page = self.client.get(rental.get_absolute_url())
        self.assertContains(page, "Profit Calculation Method")
        self.assertContains(page, "Revenue share: the agreed percentage")


class ListTests(PartnershipTestCase):
    def test_owner_and_renter_lists(self):
        _response, p = self.propose()
        self.client.force_login(self.owner)
        page = self.client.get(reverse("workspace:owner", args=["proposals"]) + "?f=open")
        self.assertContains(page, p.code)
        self.assertContains(page, 'data-dialog="proposal-accept"')
        self.assertNotContains(self.client.get(reverse("workspace:owner", args=["proposals"]) + "?f=closed"), p.code)
        self.client.force_login(self.renter)
        self.assertContains(self.client.get(reverse("workspace:sme", args=["proposals"])), p.code)
        mine = self.client.get(reverse("workspace:sme", args=["requests"]) + "?tab=partner")
        self.assertContains(mine, p.code)
        self.assertContains(mine, "owner share")
        self.assertNotContains(self.client.get(reverse("workspace:sme", args=["requests"]) + "?tab=fixed"), p.code)
        overview = self.client.get(reverse("workspace:sme", args=["overview"]))
        self.assertContains(overview, "Recent requests and proposals")

    def test_list_posts_return_to_the_list(self):
        _response, p = self.propose()
        url = reverse("workspace:owner", args=["proposals"]) + "?f=open"
        self.client.force_login(self.owner)
        response = self.client.post(p.get_absolute_url(), {"action": "negotiate", "note": "Lower please", "next": url})
        self.assertRedirects(response, url, fetch_redirect_response=False)
        response = self.client.post(p.get_absolute_url(), {"action": "reject", "next": "https://evil.example/"})
        self.assertRedirects(response, p.get_absolute_url(), fetch_redirect_response=False)

    def test_partnership_rentals_stay_out_of_fixed_request_lists(self):
        _response, p = self.propose()
        self.act(self.owner, p, "accept")
        self.client.force_login(self.owner)
        self.assertNotContains(self.client.get(reverse("workspace:owner", args=["requests"])), p.rental.code)

    def test_removing_a_listing_declines_waiting_proposals(self):
        _response, p = self.propose()
        self.client.force_login(self.owner)
        self.client.post(reverse("workspace:owner", args=["equipment"]), {"machine": self.machine.pk, "action": "remove"})
        p.refresh_from_db()
        self.assertEqual(p.status, S.REJECTED)
        self.assertTrue(Machine.objects.get(pk=self.machine.pk).is_removed)


class AdminTableTests(PartnershipTestCase):
    def test_admin_tables_escape_plain_text(self):
        from apps.accounts.models import User
        from apps.accounts.tests.helpers import make_user

        Company.objects.filter(pk=self.renter.company.pk).update(name="<img src=x onerror=alert(1)>")
        _response, p = self.propose()
        self.act(self.owner, p, "accept")
        self.client.force_login(make_user(User.Role.ADMIN, email="admin@example.com"))
        data = self.client.get(reverse("rentals:data"), {"draw": "1"}).json()["data"]
        self.assertEqual(data[0]["renter"], "&lt;img src=x onerror=alert(1)&gt;")
        self.assertIn("<a href=", data[0]["request"])

