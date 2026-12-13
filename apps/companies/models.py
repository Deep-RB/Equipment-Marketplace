"""Company profiles, verification documents and the verification history.

Each provider or renter account has one company. An administrator checks the
company's documents by hand and approves it; MAKRON is not connected to any
government registry.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .storage import private_storage

DIVISIONS = ["Dhaka", "Chattogram", "Rajshahi", "Khulna", "Sylhet", "Rangpur", "Barishal", "Mymensingh"]


def logo_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower()
    return f"logos/{uuid.uuid4().hex}.{ext}"


def document_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower()
    return f"documents/{instance.company_id}/{uuid.uuid4().hex}.{ext}"


class Company(models.Model):
    class Status(models.TextChoices):
        UNVERIFIED = "unverified", _("Not submitted")
        PENDING = "pending", _("Pending")
        UNDER_REVIEW = "under_review", _("Under Review")
        INFO_REQUESTED = "info_requested", _("Additional Information Requested")
        VERIFIED = "verified", _("Approved")
        REJECTED = "rejected", _("Rejected")

    # Waiting for the administrator (or, for INFO_REQUESTED, for the company's answer).
    WAITING = (Status.PENDING, Status.UNDER_REVIEW, Status.INFO_REQUESTED)
    # The company may (re)send its application from these.
    SUBMITTABLE = (Status.UNVERIFIED, Status.REJECTED, Status.INFO_REQUESTED)
    # Changing one of these after submitting sends the company back for review.
    IDENTITY_FIELDS = ("name", "reg_no", "license_no", "address", "district", "caab_applicable", "caab_no")

    class Caab(models.TextChoices):
        NO = "no", _("No, it does not apply")
        YES = "yes", _("Yes, it applies")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="company")
    name = models.CharField(_("Registered Company Name"), max_length=200)
    industry = models.ForeignKey("catalog.Industry", on_delete=models.PROTECT, related_name="companies",
                                 verbose_name=_("Industry"))
    business_category = models.CharField(_("Business category"), max_length=120, blank=True)
    reg_no = models.CharField(_("Company Registration Number"), max_length=60)
    license_no = models.CharField(_("Trade License Number"), max_length=60, blank=True)
    caab_applicable = models.CharField(_("Does a CAAB number legally apply to your company or activity?"),
                                       max_length=3, choices=Caab.choices)
    caab_no = models.CharField(_("CAAB Number"), max_length=60, blank=True)
    address = models.CharField(_("Company Address"), max_length=255)
    division = models.CharField(_("Division"), max_length=20, blank=True, choices=[(d, _(d)) for d in DIVISIONS])
    district = models.CharField(_("District"), max_length=60)
    city = models.CharField(_("City"), max_length=80, blank=True)
    contact = models.CharField(_("Contact Person"), max_length=120)
    phone = models.CharField(_("Phone Number"), max_length=20)
    email = models.EmailField(_("Company Email"))
    website = models.URLField(_("Website"), blank=True)
    founded = models.PositiveSmallIntegerField(_("Year established"), null=True, blank=True)
    specializations = models.TextField(_("Industrial specializations"), blank=True)
    description = models.TextField(_("Company Description"), blank=True)
    logo = models.ImageField(_("Company Logo"), upload_to=logo_path, blank=True)
    # Renters only: what they make and need (the prototype's "Production Needs").
    requirements = models.JSONField(default=dict, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.UNVERIFIED, db_index=True)
    review_note = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "companies"
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("reg_no"), name="company_reg_no_unique_ci")]

    def __str__(self):
        return self.name

    @property
    def role(self):
        return self.user.role

    @property
    def is_verified(self):
        return self.status == self.Status.VERIFIED

    @property
    def can_submit(self):
        return self.status in self.SUBMITTABLE

    @property
    def badge(self):
        """CSS modifier for the status badge."""
        return {"verified": "ok", "rejected": "bad", "unverified": ""}.get(self.status, "mid")

    @property
    def location(self):
        parts = []
        for part in (self.city, self.district, self.division):
            if part and not any(part.lower() in p.lower() for p in parts):
                parts.append(part)
        return ", ".join(parts)

    @property
    def initials(self):
        return "".join(w[0] for w in self.name.split()[:2]).upper()

    def required_doc_types(self):
        types = [Document.Type.REGISTRATION]
        if self.caab_applicable == self.Caab.YES:
            types.append(Document.Type.CAAB)
        return types

    def missing_doc_types(self):
        """Required document types with no pending or accepted upload."""
        have = set(self.documents.exclude(review=Document.Review.REJECTED).values_list("doc_type", flat=True))
        return [t for t in self.required_doc_types() if t not in have]

    def checklist(self):
        keys = ["identity", "registration", "address", "contact"]
        if self.caab_applicable == self.Caab.YES:
            keys.append("caab")
        return keys


CHECKS = {
    "identity": _("Company identity matches the documents"),
    "registration": _("Registration number matches the certificate"),
    "address": _("Company address is confirmed"),
    "contact": _("Contact person and details are plausible"),
    "caab": _("CAAB number matches the CAAB certificate"),
}


class Document(models.Model):
    class Type(models.TextChoices):
        REGISTRATION = "registration", _("Company registration certificate")
        TRADE_LICENCE = "trade_licence", _("Trade licence")
        CAAB = "caab", _("CAAB certificate")
        ADDRESS = "address", _("Address proof")
        AUTHORISED_ID = "authorised_id", _("Authorised person ID")
        OTHER = "other", _("Other")

    class Review(models.TextChoices):
        PENDING = "pending", _("Pending")
        ACCEPTED = "accepted", _("Accepted")
        REJECTED = "rejected", _("Rejected")

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField(_("Document type"), max_length=20, choices=Type.choices)
    file = models.FileField(storage=private_storage, upload_to=document_path, max_length=200)
    original_name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=40)
    size = models.PositiveIntegerField()
    review = models.CharField(max_length=10, choices=Review.choices, default=Review.PENDING)
    note = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["uploaded_at", "id"]

    def __str__(self):
        return f"{self.get_doc_type_display()} · {self.original_name}"

    @property
    def badge(self):
        return {"accepted": "ok", "rejected": "bad"}.get(self.review, "mid")

    @property
    def can_delete(self):
        """The company may remove an upload unless it was accepted or the
        administrator is looking at the application right now."""
        return self.review != self.Review.ACCEPTED and self.company.status not in (
            Company.Status.PENDING, Company.Status.UNDER_REVIEW)


class Event(models.Model):
    """One step in a company's verification history."""

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=20, choices=Company.Status.choices)
    note = models.TextField(blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    checks = models.CharField(max_length=120, blank=True)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "id"]

    def __str__(self):
        return f"{self.company} → {self.get_status_display()}"

    @property
    def badge(self):
        return {"verified": "ok", "rejected": "bad", "unverified": ""}.get(self.status, "mid")
