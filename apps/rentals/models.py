"""Rentals: the request, its history, the agreement both companies accept (one
row per version), the payment schedule and the message thread. Follows the
prototype (makron/web/src/demo/server.ts: requests).

A fixed rental starts as a renter's request (Phase 5). A partnership rental is
made when an owner accepts a production partnership proposal (Phase 6,
apps.partnerships): it starts at Approved, has no rental charge and ends with
the renter's production report, from which the owner's share is worked out."""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils.timezone import localtime
from django.utils.translation import gettext_lazy as _

from apps.companies.models import Company
from apps.machines.models import Machine


class RentalQuerySet(models.QuerySet):
    def for_user(self, user):
        """What a person may open: their own company's rentals; administrators all."""
        if user.is_platform_admin:
            return self
        return self.filter(Q(renter__user=user) | Q(provider__user=user))

    def overlapping(self, start, end):
        return self.filter(start__lte=end, end__gte=start)


class Rental(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        UNDER_REVIEW = "under_review", _("Under Review")
        NEGOTIATION = "negotiation", _("Negotiation")
        APPROVED = "approved", _("Approved")
        PAYMENT_PENDING = "payment_pending", _("Payment Pending")
        CONFIRMED = "confirmed", _("Confirmed")
        ACTIVE = "active", _("Active")
        COMPLETED = "completed", _("Completed")
        REJECTED = "rejected", _("Rejected")
        CANCELLED = "cancelled", _("Cancelled")

    S = Status
    OPEN = (S.PENDING, S.UNDER_REVIEW, S.NEGOTIATION)               # waiting for the provider
    LIVE = (S.APPROVED, S.PAYMENT_PENDING, S.CONFIRMED, S.ACTIVE)   # agreed or running
    BLOCKING = (S.CONFIRMED, S.ACTIVE)                              # the machine is booked
    CANCELLABLE = (*OPEN, S.APPROVED, S.PAYMENT_PENDING)            # before any payment
    ENDED = (S.COMPLETED, S.REJECTED, S.CANCELLED)

    class Kind(models.TextChoices):
        FIXED = "fixed", _("Fixed Rental")
        PARTNERSHIP = "partnership", _("Production Partnership")

    class Share(models.TextChoices):
        REVENUE = "revenue", _("Revenue Share")
        PROFIT = "profit", _("Profit Share")

    class Mode(models.TextChoices):
        ONSITE = "onsite", _("On-site (owner's factory)")
        OFFSITE = "offsite", _("Off-site (your factory)")

    class Unit(models.TextChoices):
        HOUR = "hour", _("Hourly rate (8 hours a day)")
        DAY = "day", _("Daily rental price")
        MONTH = "month", _("Monthly rate")
        AGREED = "agreed", _("Agreed total")
        SHARE = "share", _("Revenue or profit share")

    HOURS_PER_DAY = 8

    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.FIXED, db_index=True)
    machine = models.ForeignKey(Machine, on_delete=models.PROTECT, related_name="rentals")
    renter = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="rentals_taken")
    provider = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="rentals_given")
    start = models.DateField(_("Start Date"))
    end = models.DateField(_("End Date"))
    mode = models.CharField(_("Where will the machine be used?"), max_length=10, choices=Mode.choices)
    location = models.CharField(_("Usage location"), max_length=200)
    usage = models.TextField(_("What will you produce or process?"), max_length=2000)
    notes = models.TextField(_("Additional notes"), max_length=2000, blank=True)
    business = models.CharField(_("Business name"), max_length=200)
    contact = models.CharField(_("Contact person"), max_length=120)
    phone = models.CharField(_("Contact number"), max_length=20)
    unit = models.CharField(max_length=6, choices=Unit.choices)
    units = models.PositiveIntegerField()
    rate = models.BigIntegerField(help_text="Price per unit in paisa when the request was sent.")
    total = models.BigIntegerField(help_text="Rental charge in paisa; for a partnership, the owner's share once settled.")
    share_model = models.CharField(max_length=8, choices=Share.choices, blank=True)
    share_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    # A partnership's final production report: {"amount", "note", "at", "share", "confirmed_at"}.
    report = models.JSONField(null=True, blank=True)
    # The provider's counter-offer while in Negotiation: {"start", "end", "total", "note"}.
    proposal = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = RentalQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(end__gte=F("start")), name="rental_end_after_start"),
            models.CheckConstraint(condition=Q(total__gt=0) | Q(kind="partnership"), name="rental_total_positive"),
        ]

    def __str__(self):
        return f"{self.code} {self.machine}"

    def get_absolute_url(self):
        return reverse("rentals:detail", args=[self.pk])

    @property
    def code(self):
        year = self.created_at.year if self.created_at else ""
        return f"REQ-{year}-{self.pk:03d}"

    @property
    def total_taka(self):
        """The charge in taka for a form field: "4500" or "4500.50"."""
        whole, cents = divmod(self.total, 100)
        return f"{whole}.{cents:02d}" if cents else str(whole)

    @property
    def days(self):
        return (self.end - self.start).days + 1

    @property
    def is_partnership(self):
        return self.kind == self.Kind.PARTNERSHIP

    @property
    def share_display(self):
        return format(self.share_pct.normalize(), "f") if self.share_pct is not None else ""

    @property
    def is_open(self):
        return self.status in self.OPEN

    @property
    def badge(self):
        return {self.S.COMPLETED: "ok", self.S.CONFIRMED: "ok", self.S.ACTIVE: "ok", self.S.APPROVED: "ok",
                self.S.REJECTED: "bad", self.S.CANCELLED: "bad"}.get(self.status, "mid")

    @property
    def agreement(self):
        return self.agreements.order_by("-version").first()

    def calendar_end(self):
        return self.end + timedelta(days=1)


class Event(models.Model):
    """One line of a rental's status history."""

    rental = models.ForeignKey(Rental, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=16, choices=Rental.Status.choices)
    note = models.CharField(max_length=500, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]


class Agreement(models.Model):
    """The rental agreement. Revising the terms makes a new version, and both
    companies accept the latest one. terms is a snapshot, so later edits to the
    machine or the companies do not change what was agreed."""

    rental = models.ForeignKey(Rental, on_delete=models.CASCADE, related_name="agreements")
    version = models.PositiveSmallIntegerField()
    terms = models.JSONField()
    provider_at = models.DateTimeField(null=True, blank=True)
    renter_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["rental", "version"]
        constraints = [models.UniqueConstraint(fields=["rental", "version"], name="agreement_version_unique")]

    @property
    def accepted(self):
        return bool(self.provider_at and self.renter_at)


class Payment(models.Model):
    """The payment schedule that both acceptances create (and, for a
    partnership, the owner's share once the report is confirmed)."""

    class Kind(models.TextChoices):
        ADVANCE = "advance", _("Advance")
        FULL = "full", _("Full payment")
        REMAINING = "remaining", _("Remaining balance")
        SHARE = "share", _("Owner's share")

    class Due(models.TextChoices):
        BEFORE_START = "before_start", _("Before start")
        AFTER_COMPLETION = "after_completion", _("After completion")

    class State(models.TextChoices):
        DUE = "due", _("Due")
        SCHEDULED = "scheduled", _("Scheduled")
        PAID = "paid", _("Paid")
        VOID = "void", _("Void")

    rental = models.ForeignKey(Rental, on_delete=models.CASCADE, related_name="payments")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.BigIntegerField()
    due = models.CharField(max_length=16, choices=Due.choices)
    state = models.CharField(max_length=10, choices=State.choices)
    method = models.CharField(max_length=40, blank=True)
    reference = models.CharField(max_length=60, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        ordering = ["rental", "id"]

    @property
    def badge(self):
        return {self.State.PAID: "ok", self.State.VOID: "bad"}.get(self.state, "mid")

    @property
    def code(self):
        """The receipt number, e.g. RCT-2026-007 (the year it was paid)."""
        return f"RCT-{localtime(self.paid_at).year if self.paid_at else '0000'}-{self.pk:03d}"


class Message(models.Model):
    rental = models.ForeignKey(Rental, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    body = models.TextField(max_length=2000)
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]
