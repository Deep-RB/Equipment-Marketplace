"""Reviews and disputes on rentals (the prototype's trust.tsx, request.tsx and
admin.tsx, with demo/server.ts: rate, dispute, reviews)."""
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.companies.storage import private_storage
from apps.machines.models import Machine
from apps.rentals.models import Rental

SCORES = ("rating", "quality", "reliability", "communication", "timeliness")


def score_field(label):
    return models.PositiveSmallIntegerField(label, validators=[MinValueValidator(1), MaxValueValidator(5)])


class ReviewQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(hidden=False)

    def of_machines(self):
        """What renters wrote about a machine (its rating on the marketplace)."""
        return self.visible().filter(by_provider=False)


class Review(models.Model):
    """One party's review of a completed rental. A renter rates the machine and
    its provider; a provider rates the renter."""
    rental = models.ForeignKey(Rental, on_delete=models.CASCADE, related_name="reviews")
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name="reviews")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_written")
    target = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews_received")
    by_provider = models.BooleanField(default=False)
    rating = score_field(_("Overall rating (1–5)"))
    quality = score_field(_("Machine Quality"))
    reliability = score_field(_("Provider Reliability"))
    communication = score_field(_("Communication"))
    timeliness = score_field(_("Timeliness"))
    body = models.TextField(_("Written Review"), max_length=1000, blank=True)
    hidden = models.BooleanField(default=False)
    hidden_reason = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(null=True, blank=True)

    objects = ReviewQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["rental", "author"], name="one_review_per_party")]

    def __str__(self):
        return f"{self.rating}★ {self.rental}"

    @property
    def company_name(self):
        """The author's company, as the review is signed."""
        return (self.rental.provider if self.by_provider else self.rental.renter).name

    @property
    def details(self):
        """The four detail scores with their labels (they differ for a provider's review)."""
        return list(zip(score_labels(self.by_provider)[1:], (self.quality, self.reliability, self.communication,
                                                             self.timeliness)))


def score_labels(by_provider):
    """The prototype's labels(): a provider rates care of the machine and the renter's reliability."""
    return [_("Overall rating (1–5)"), _("Care of machine") if by_provider else _("Machine Quality"),
            _("Renter Reliability") if by_provider else _("Provider Reliability"), _("Communication"),
            _("Timeliness")]


def rounded_rating(value):
    """One decimal, half up, as the prototype's Math.round(10 × average) / 10."""
    if value is None:
        return None
    return int(value * 10 + 0.5) / 10


def evidence_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower()
    return f"evidence/{instance.rental_id}/{uuid.uuid4().hex}.{ext}"


class Dispute(models.Model):
    """A complaint about a rental, or a request to cancel one that is already
    paid. An administrator decides it under the agreed terms."""

    class Category(models.TextChoices):
        DAMAGE = "damage", _("Machine Damage")
        NOT_AVAILABLE = "not_available", _("Machine Not Available")
        PAYMENT = "payment", _("Payment Issues")
        SPECS = "specs", _("Incorrect Machine Specifications")
        LATE = "late", _("Late Return")
        OTHER = "other", _("Other")
        CANCELLATION = "cancellation", _("Cancellation Request")

    class Status(models.TextChoices):
        OPEN = "open", _("Open")
        UNDER_REVIEW = "under_review", _("Under Review")
        RESOLVED = "resolved", _("Resolved")
        REJECTED = "rejected", _("Rejected")

    class Refund(models.TextChoices):
        NOT_DECIDED = "not_decided", _("Not decided")
        NONE = "none", _("No refund")
        PENDING = "pending", _("Refund pending")
        REFUNDED = "refunded", _("Refunded")

    rental = models.ForeignKey(Rental, on_delete=models.CASCADE, related_name="disputes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    category = models.CharField(_("Category"), max_length=16, choices=Category.choices)
    details = models.TextField(_("Details"), max_length=2000)
    evidence = models.FileField(storage=private_storage, upload_to=evidence_path, max_length=200, blank=True)
    evidence_name = models.CharField(max_length=200, blank=True)
    evidence_type = models.CharField(max_length=40, blank=True)
    status = models.CharField(_("Status"), max_length=14, choices=Status.choices, default=Status.OPEN)
    refund = models.CharField(_("Refund Status"), max_length=12, choices=Refund.choices, default=Refund.NOT_DECIDED)
    resolution = models.TextField(_("Resolution under the agreed terms"), max_length=2000, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.rental.code} · {self.get_category_display()}"

    @property
    def badge(self):
        return {"open": "mid", "under_review": "mid", "resolved": "ok", "rejected": "bad"}[self.status]
