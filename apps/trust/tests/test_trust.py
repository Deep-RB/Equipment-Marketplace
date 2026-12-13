from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.machines.tests.helpers import machine, provider, today
from apps.notifications.models import Notification
from apps.rentals.models import Payment, Rental
from apps.rentals.tests.test_rentals import renter
from apps.trust.models import Dispute, Review

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
SCORES = {"rating": "4", "quality": "5", "reliability": "4", "communication": "3", "timeliness": "4",
          "body": "Ran well all week."}


def rental(m, company, status=Rental.Status.COMPLETED, days_ago=10):
    start = today() - timedelta(days=days_ago)
    return Rental.objects.create(machine=m, renter=company, provider=m.company, start=start, end=start + timedelta(days=2),
                                 mode="onsite", location="Dhaka", usage="Parts", business="Buyer Foods",
                                 contact="Buyer", phone="01812345678", unit="day", units=3, rate=100, total=300,
                                 status=status)


class TrustTestCase(TestCase):
    def setUp(self):
        self.company = provider()
        self.owner = self.company.user
        self.machine = machine(self.company)
        self.renter = renter()
        self.rental = rental(self.machine, self.renter.company)
        self.admin = make_user(User.Role.ADMIN, email="admin@example.com")

    def review(self, user=None, rental_obj=None, **data):
        self.client.force_login(user or self.renter)
        return self.client.post(reverse("trust:review", args=[(rental_obj or self.rental).pk]), {**SCORES, **data})


class ReviewTests(TrustTestCase):
    def test_renter_reviews_completed_rental(self):
        self.client.force_login(self.renter)
        self.assertContains(self.client.get(reverse("rentals:detail", args=[self.rental.pk])), "Rate this rental")
        self.review()
        review = Review.objects.get()
        self.assertEqual((review.target, review.machine, review.by_provider), (self.owner, self.machine, False))
        self.assertTrue(Notification.objects.filter(user=self.owner, text="You received a review").exists())
        page = self.client.get(reverse("rentals:detail", args=[self.rental.pk]))
        self.assertNotContains(page, "Rate this rental")
        self.assertContains(page, "Ran well all week.")

    def test_one_review_each_and_only_when_completed(self):
        self.review()
        self.review(rating="1")
        self.assertEqual(Review.objects.get().rating, 4)
        live = rental(self.machine, self.renter.company, status=Rental.Status.CONFIRMED, days_ago=-20)
        self.review(rental_obj=live)
        self.assertEqual(Review.objects.count(), 1)

    def test_strangers_cannot_review(self):
        stranger = renter(email="other@example.com")
        self.assertEqual(self.review(user=stranger).status_code, 404)

    def test_provider_review_uses_its_own_labels(self):
        self.client.force_login(self.owner)
        page = self.client.get(reverse("rentals:detail", args=[self.rental.pk]))
        self.assertContains(page, "Care of machine")
        self.assertContains(page, "Renter Reliability")
        self.review(user=self.owner)
        review = Review.objects.get()
        self.assertTrue(review.by_provider)
        self.assertEqual(review.target, self.renter)

    def test_machine_rating_counts_only_visible_renter_reviews(self):
        self.review()
        second = rental(self.machine, renter(email="b@example.com").company)
        self.review(user=second.renter.user, rental_obj=second, rating="5")
        self.review(user=self.owner, rating="1")                       # about the renter, not the machine
        page = self.client.get(self.machine.get_absolute_url())
        self.assertContains(page, "Reviews and Ratings")
        self.assertContains(page, "4.5")
        Review.objects.filter(rating=5).update(hidden=True)
        self.assertContains(self.client.get(self.machine.get_absolute_url()), "4.0")

    def test_rating_on_cards_and_highest_rated_sort(self):
        better = machine(self.company, name="Better Mill")
        other = rental(better, self.renter.company)
        self.review()
        self.review(rental_obj=other, rating="5")
        page = self.client.get(reverse("core:explore") + "?sort=rating")
        self.assertContains(page, "Highest Rated")
        html = page.content.decode()
        self.assertLess(html.index("Better Mill"), html.index("CNC Mill"))

    def test_edit_and_delete_own_review(self):
        self.review()
        review = Review.objects.get()
        data = {f"r{review.pk}-{k}": v for k, v in {**SCORES, "rating": "2", "body": "Changed"}.items()}
        self.client.post(reverse("trust:edit_review", args=[review.pk]), data)
        review.refresh_from_db()
        self.assertEqual((review.rating, review.body), (2, "Changed"))
        self.assertIsNotNone(review.updated_at)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(reverse("trust:delete_review", args=[review.pk])).status_code, 404)
        self.client.force_login(self.renter)
        self.client.post(reverse("trust:delete_review", args=[review.pk]))
        self.assertFalse(Review.objects.exists())

    def test_hidden_review_cannot_be_changed(self):
        self.review()
        review = Review.objects.get()
        review.hidden = True
        review.save()
        self.client.post(reverse("trust:delete_review", args=[review.pk]))
        self.assertTrue(Review.objects.exists())

    def test_workspace_reviews_page(self):
        self.review()
        self.client.force_login(self.owner)
        page = self.client.get(reverse("workspace:owner", args=["reviews"]))
        self.assertContains(page, "About you")
        self.assertContains(page, "Ran well all week.")

    def test_admin_hides_restores_and_removes(self):
        self.review()
        review = Review.objects.get()
        self.client.force_login(self.admin)
        url = reverse("workspace:admin", args=["reviews"])
        self.assertContains(self.client.get(url), "Ratings by machine")
        self.client.post(url, {"id": review.pk, "action": "hide", "reason": ""})
        review.refresh_from_db()
        self.assertFalse(review.hidden)                                   # a reason is needed
        self.client.post(url, {"id": review.pk, "action": "hide", "reason": "Personal details"})
        review.refresh_from_db()
        self.assertTrue(review.hidden)
        self.assertTrue(Notification.objects.filter(
            user=self.renter, text="An administrator changed the visibility of your review").exists())
        self.client.post(url, {"id": review.pk, "action": "restore"})
        review.refresh_from_db()
        self.assertFalse(review.hidden)
        self.client.post(url, {"id": review.pk, "action": "remove"})
        self.assertFalse(Review.objects.exists())


class DisputeTests(TrustTestCase):
    def setUp(self):
        super().setUp()
        import shutil
        import tempfile
        folder = tempfile.mkdtemp(prefix="makron-test-")
        self.enterContext(override_settings(PRIVATE_MEDIA_ROOT=folder))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)

    def dispute(self, user=None, rental_obj=None, **data):
        self.client.force_login(user or self.renter)
        return self.client.post(reverse("trust:dispute", args=[(rental_obj or self.rental).pk]),
                                {"category": "damage", "details": "A belt snapped.", **data})

    def test_report_with_evidence(self):
        self.dispute(evidence=SimpleUploadedFile("photo.png", PNG, content_type="image/png"))
        dispute = Dispute.objects.get()
        self.assertEqual((dispute.status, dispute.refund, dispute.evidence_type), ("open", "not_decided", "image/png"))
        self.assertTrue(Notification.objects.filter(user=self.owner,
                                                    text="A dispute or cancellation request was opened").exists())
        self.assertTrue(Notification.objects.filter(user=self.admin, text="A dispute needs review").exists())
        url = reverse("trust:evidence", args=[dispute.pk])
        self.client.force_login(self.owner)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Security-Policy"], "sandbox")
        response.close()
        self.client.force_login(renter(email="other@example.com"))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_evidence_must_be_pdf_or_image(self):
        self.dispute(evidence=SimpleUploadedFile("notes.png", b"MZ not an image", content_type="image/png"))
        self.assertFalse(Dispute.objects.exists())

    def test_cancellation_request_only_after_confirmation(self):
        self.dispute(category="cancellation", details="Plans changed")
        self.assertFalse(Dispute.objects.exists())                       # the rental is completed
        live = rental(self.machine, self.renter.company, status=Rental.Status.CONFIRMED, days_ago=-20)
        self.client.force_login(self.renter)
        self.assertContains(self.client.get(reverse("rentals:detail", args=[live.pk])), "Request cancellation")
        self.dispute(rental_obj=live, category="cancellation", details="Plans changed")
        self.assertEqual(Dispute.objects.get().category, "cancellation")

    def test_admin_decides_and_cancels_the_booking(self):
        live = rental(self.machine, self.renter.company, status=Rental.Status.CONFIRMED, days_ago=-20)
        payment = Payment.objects.create(rental=live, kind=Payment.Kind.REMAINING, amount=100,
                                         due=Payment.Due.AFTER_COMPLETION, state=Payment.State.SCHEDULED)
        self.dispute(rental_obj=live, category="cancellation", details="Plans changed")
        dispute = Dispute.objects.get()
        self.client.force_login(self.admin)
        url = reverse("workspace:admin", args=["disputes"])
        self.assertContains(self.client.get(url), "Save decision")
        prefix = f"d{dispute.pk}"
        self.client.post(url, {"id": dispute.pk, f"{prefix}-status": "resolved", f"{prefix}-refund": "none",
                               f"{prefix}-resolution": ""})
        dispute.refresh_from_db()
        self.assertEqual(dispute.status, "open")                          # the resolution is required
        self.client.post(url, {"id": dispute.pk, f"{prefix}-status": "resolved", f"{prefix}-refund": "none",
                               f"{prefix}-resolution": "Cancelled under the terms", f"{prefix}-cancel_booking": "on"})
        dispute.refresh_from_db()
        live.refresh_from_db()
        self.assertEqual((dispute.status, dispute.decided_by), ("resolved", self.admin))
        self.assertEqual(live.status, Rental.Status.CANCELLED)
        payment.refresh_from_db()
        self.assertEqual(payment.state, Payment.State.VOID)
        for user in (self.owner, self.renter):
            self.assertTrue(Notification.objects.filter(user=user, text="A dispute was updated").exists())
