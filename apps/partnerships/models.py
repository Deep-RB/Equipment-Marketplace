"""Production partnership proposals (Phase 6), as in the prototype
(makron/web/src/partner.tsx and demo/server.ts: proposals).

Instead of paying a fixed rent, a renter proposes a production project and
offers the machine's owner a share of its revenue or profit. The owner reviews,
asks to negotiate, rejects or accepts; accepting makes a partnership rental
(apps.rentals) with the agreement both companies accept. The proposal then
follows that rental to Completed or Cancelled."""
from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.companies.models import Company
from apps.machines.models import Machine
from apps.rentals.models import Rental


def share_of(amount, pct):
    """pct % (two decimals allowed) of a paisa amount, rounded to the nearest
    paisa, as the prototype's shareCalc."""
    basis_points = int((pct * 100).to_integral_value()) if hasattr(pct, "to_integral_value") else round(pct * 100)
    return (amount * basis_points + 5000) // 10000


class ProposalQuerySet(models.QuerySet):
    def for_user(self, user):
        if user.is_platform_admin:
            return self
        return self.filter(Q(renter__user=user) | Q(provider__user=user))


class Proposal(models.Model):
    class Status(models.TextChoices):
        PENDING_REVIEW = "pending_review", _("Pending Review")
        UNDER_REVIEW = "under_review", _("Under Review")
        NEGOTIATION = "negotiation", _("Negotiation")
        APPROVED = "approved", _("Approved")
        COMPLETED = "completed", _("Completed")
        REJECTED = "rejected", _("Rejected")
        WITHDRAWN = "withdrawn", _("Withdrawn")
        CANCELLED = "cancelled", _("Cancelled")

    S = Status
    OPEN = (S.PENDING_REVIEW, S.UNDER_REVIEW, S.NEGOTIATION)   # waiting for the owner's decision
    CLOSED = (S.REJECTED, S.WITHDRAWN, S.CANCELLED)

    Model = Rental.Share

    class Unit(models.TextChoices):
        PIECES = "pieces", _("pieces")
        UNITS = "units", _("units")
        PACKS = "packs", _("packs")
        KG = "kg", _("kg")
        TONNES = "tonnes", _("tonnes")
        METRES = "metres", _("metres")
        SETS = "sets", _("sets")

    machine = models.ForeignKey(Machine, on_delete=models.PROTECT, related_name="proposals")
    renter = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="proposals_sent")
    provider = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="proposals_received")

    business = models.CharField(_("Business name"), max_length=200)
    contact = models.CharField(_("Contact person"), max_length=120)
    phone = models.CharField(_("Contact number"), max_length=20)
    location = models.CharField(_("Business location"), max_length=200)

    project = models.CharField(_("Project name"), max_length=200)
    product = models.CharField(_("Product to be manufactured"), max_length=200)
    description = models.TextField(_("Project description"), max_length=2000)
    quantity = models.PositiveIntegerField(_("Production quantity"))
    unit = models.CharField(_("Unit of measurement"), max_length=8, choices=Unit.choices, default=Unit.PIECES)
    duration = models.CharField(_("Expected project duration (e.g. 3 weeks)"), max_length=100)
    start = models.DateField(_("Expected start date"))
    end = models.DateField(_("Expected completion date"))

    model = models.CharField(_("Sharing model"), max_length=8, choices=Model.choices)
    pct = models.DecimalField(_("Proposed owner share (%)"), max_digits=5, decimal_places=2)
    # Estimates in paisa.
    revenue = models.BigIntegerField(_("Estimated total project revenue (BDT)"))
    raw = models.BigIntegerField(_("Raw material cost (BDT)"), default=0)
    labour = models.BigIntegerField(_("Labour cost (BDT)"), default=0)
    power = models.BigIntegerField(_("Electricity and operating cost (BDT)"), default=0)
    other = models.BigIntegerField(_("Other agreed direct costs (BDT)"), default=0)

    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING_REVIEW, db_index=True)
    note = models.CharField(max_length=1000, blank=True, help_text="The latest note from either side.")
    rental = models.OneToOneField(Rental, null=True, blank=True, on_delete=models.SET_NULL, related_name="partnership")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProposalQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(end__gte=F("start")), name="proposal_end_after_start"),
            models.CheckConstraint(condition=Q(revenue__gt=0), name="proposal_revenue_positive"),
            models.CheckConstraint(condition=Q(pct__gt=0) & Q(pct__lt=100), name="proposal_pct_range"),
        ]

    def __str__(self):
        return f"{self.code} {self.project}"

    def get_absolute_url(self):
        return reverse("partnerships:detail", args=[self.pk])

    @property
    def code(self):
        year = self.created_at.year if self.created_at else ""
        return f"PRP-{year}-{self.pk:03d}"

    # ---- the prototype's shares() ----
    @property
    def costs(self):
        return self.raw + self.labour + self.power + self.other

    @property
    def profit(self):
        return self.revenue - self.costs

    @property
    def owner_share(self):
        base = self.revenue if self.model == self.Model.REVENUE else max(self.profit, 0)
        return share_of(base, self.pct)

    @property
    def renter_share(self):
        base = self.revenue if self.model == self.Model.REVENUE else max(self.profit, 0)
        return base - self.owner_share

    @property
    def pct_display(self):
        return format(self.pct.normalize(), "f")

    @property
    def days(self):
        return (self.end - self.start).days + 1

    @property
    def is_open(self):
        return self.status in self.OPEN

    @property
    def badge(self):
        return {self.S.APPROVED: "ok", self.S.COMPLETED: "ok", self.S.REJECTED: "bad", self.S.WITHDRAWN: "bad",
                self.S.CANCELLED: "bad"}.get(self.status, "mid")


class ProposalEvent(models.Model):
    """One line of a proposal's status history."""

    proposal = models.ForeignKey(Proposal, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=16, choices=Proposal.Status.choices)
    note = models.CharField(max_length=1000, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["at", "id"]
