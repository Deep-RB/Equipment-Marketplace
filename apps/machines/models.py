"""Machines that providers list, their photos, blocked dates and maintenance log,
and the machines renters save.

Money is stored in paisa (1 taka = 100 paisa) as whole numbers, as in the
prototype, so sums never have rounding errors."""
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Case, F, Q, Value, When
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.utils.translation import gettext_noop as N_

from .photos import STOCK_CHOICES, stock_credit, stock_url

# Used when the provider leaves a responsibility empty (shown translated on Bangla pages).
STANDARD_TERMS = {
    "agreement_duration": N_("As per each rental request"),
    "t_operator": N_("Provider supplies one trained operator"),
    "t_transport": N_("Renter arranges and pays transport for off-site use"),
    "t_maintenance": N_("Provider handles routine maintenance"),
    "t_damage": N_("Renter pays for damage caused by misuse"),
    "t_return": N_("Return in the same condition, allowing normal wear"),
}
MAX_PHOTOS = 6


class MachineQuerySet(models.QuerySet):
    def listed(self):
        """Machines anyone can see in the marketplace: approved, published, not
        removed, from a verified company whose account is not suspended."""
        return self.filter(status=Machine.Status.APPROVED, is_published=True, is_removed=False,
                           company__status="verified", company__user__is_active=True)

    def with_day_price(self):
        """Adds day_price (paisa): the fixed-rental price per day, None when
        only a partnership is offered. Hourly = 8 hours a day, monthly / 30."""
        return self.annotate(day_price=Case(
            When(fixed_on=False, then=Value(None)),
            When(rate_unit="day", then=F("rate")),
            When(rate_unit="hour", then=F("rate") * 8),
            When(rate_unit="month", then=F("rate") / 30),
            default=Value(None), output_field=models.BigIntegerField()))

    def with_rating(self):
        """Adds rating_avg and review_count: what renters said in visible reviews
        (Phase 9; subqueries, so other joins cannot multiply them)."""
        from django.apps import apps
        from django.db.models import Avg, Count, IntegerField, OuterRef, Subquery
        from django.db.models.functions import Coalesce

        reviews = apps.get_model("trust", "Review").objects.filter(
            machine=OuterRef("pk"), hidden=False, by_provider=False).order_by().values("machine")
        return self.annotate(
            rating_avg=Subquery(reviews.annotate(a=Avg("rating")).values("a")[:1],
                                output_field=models.FloatField()),
            review_count=Coalesce(Subquery(reviews.annotate(n=Count("pk")).values("n")[:1],
                                           output_field=IntegerField()), 0))


class Machine(models.Model):
    class Condition(models.TextChoices):
        EXCELLENT = "excellent", _("Excellent")
        GOOD = "good", _("Good")
        FAIR = "fair", _("Fair")
        NEEDS_SERVICE = "needs_service", _("Needs service")

    class Availability(models.TextChoices):
        AVAILABLE = "available", _("Available")
        LIMITED = "limited", _("Limited Availability")
        UNAVAILABLE = "unavailable", _("Currently Unavailable")

    class Mode(models.TextChoices):
        ONSITE = "onsite", _("On-site (provider's factory)")
        OFFSITE = "offsite", _("Off-site (renter's factory)")
        BOTH = "both", _("On-site or off-site")

    class Unit(models.TextChoices):
        DAY = "day", _("Per day")
        HOUR = "hour", _("Per hour")
        MONTH = "month", _("Per month")

    class Share(models.TextChoices):
        EITHER = "either", _("Revenue or profit share")
        REVENUE = "revenue", _("Revenue share")
        PROFIT = "profit", _("Profit share")

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting for approval")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE, related_name="machines")
    category = models.ForeignKey("catalog.Category", on_delete=models.PROTECT, related_name="machines",
                                 verbose_name=_("Machine type"))
    name = models.CharField(_("Equipment name"), max_length=150)
    brand = models.CharField(_("Manufacturer"), max_length=100)
    model_no = models.CharField(_("Model"), max_length=100)
    year = models.PositiveSmallIntegerField(_("Manufacturing Year"), null=True, blank=True)
    location = models.CharField(_("Location (area, district)"), max_length=150)
    description = models.TextField(_("Description"))
    function = models.CharField(_("Machine Function"), max_length=200, blank=True)

    capacity = models.DecimalField(_("Capacity (number)"), max_digits=12, decimal_places=2,
                                   validators=[MinValueValidator(Decimal("0.01"))])
    capacity_unit = models.CharField(_("Capacity unit"), max_length=50)
    capacity_text = models.CharField(_("Production capacity (e.g. 1,200 parts per shift)"), max_length=200, blank=True)
    condition = models.CharField(_("Machine condition"), max_length=20, choices=Condition.choices,
                                 default=Condition.GOOD)
    last_service = models.DateField(_("Last Service"), null=True, blank=True)
    power = models.CharField(_("Power requirements"), max_length=150, blank=True)
    operator = models.CharField(_("Operator Availability"), max_length=200, blank=True)
    safety = models.CharField(_("Safety Certification"), max_length=200, blank=True)
    inspection = models.CharField(_("Inspection Information"), max_length=200, blank=True)
    specs = models.TextField(_("Technical specifications"), blank=True)
    requirements = models.TextField(_("Operating requirements"), blank=True)

    availability = models.CharField(_("Availability"), max_length=20, choices=Availability.choices,
                                    default=Availability.AVAILABLE)
    mode = models.CharField(_("Where the machine is used"), max_length=10, choices=Mode.choices, default=Mode.ONSITE)
    min_days = models.PositiveSmallIntegerField(_("Minimum rental period (days)"), default=1,
                                                validators=[MinValueValidator(1)])
    max_days = models.PositiveSmallIntegerField(_("Maximum rental period (days)"), default=30,
                                                validators=[MinValueValidator(1)])
    fixed_on = models.BooleanField(_("Enable Fixed Rental"), default=True)
    rate = models.BigIntegerField(_("Rental price (BDT)"), null=True, blank=True)
    rate_unit = models.CharField(_("Rental pricing unit"), max_length=5, choices=Unit.choices, default=Unit.DAY)
    partner_on = models.BooleanField(_("Enable Production Partnership"), default=False)
    share_model = models.CharField(_("Sharing model you accept"), max_length=10, choices=Share.choices, blank=True)
    share_pct = models.DecimalField(_("Preferred owner share (%)"), max_digits=5, decimal_places=2,
                                    null=True, blank=True)

    agreement_duration = models.CharField(_("Agreement Duration"), max_length=300,
                                          default=STANDARD_TERMS["agreement_duration"])
    t_operator = models.CharField(_("Operator Responsibility"), max_length=300, default=STANDARD_TERMS["t_operator"])
    t_transport = models.CharField(_("Transportation Responsibility"), max_length=300,
                                   default=STANDARD_TERMS["t_transport"])
    t_maintenance = models.CharField(_("Maintenance Responsibility"), max_length=300,
                                     default=STANDARD_TERMS["t_maintenance"])
    t_damage = models.CharField(_("Damage Responsibility"), max_length=300, default=STANDARD_TERMS["t_damage"])
    t_return = models.CharField(_("Machine Return Responsibility"), max_length=300, default=STANDARD_TERMS["t_return"])

    purchase_date = models.DateField(_("Purchase Date"), null=True, blank=True)
    price = models.BigIntegerField(_("Original Purchase Price (BDT)"), null=True, blank=True)
    salvage = models.BigIntegerField(_("Estimated Salvage Value (BDT)"), null=True, blank=True)
    life_years = models.DecimalField(_("Expected Useful Life (Years)"), max_digits=4, decimal_places=1,
                                     null=True, blank=True)

    stock_photo = models.CharField(_("Bundled photo"), max_length=60, choices=STOCK_CHOICES, blank=True)
    status = models.CharField(_("Listing"), max_length=10, choices=Status.choices, default=Status.PENDING)
    review_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    is_published = models.BooleanField(_("Published"), default=True)
    is_removed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    terms_updated_at = models.DateTimeField(null=True, blank=True)  # Adjust Terms on Asset Utilization

    objects = MachineQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "is_published", "is_removed"])]
        constraints = [models.CheckConstraint(condition=Q(min_days__lte=F("max_days")), name="machine_min_le_max_days")]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("machines:detail", args=[self.pk])

    @property
    def code(self):
        return f"MKR-M-{self.pk:05d}"

    @property
    def industry(self):
        return self.category.industry

    @property
    def per_day(self):
        """Fixed-rental price per day in paisa (None for partnership only)."""
        if not self.fixed_on or not self.rate:
            return None
        return {"day": self.rate, "hour": self.rate * 8, "month": self.rate // 30}.get(self.rate_unit)

    @property
    def rating(self):
        """The renters' average to one decimal (half up), when annotated by with_rating()."""
        average = getattr(self, "rating_avg", None)
        return None if average is None else int(average * 10 + 0.5) / 10

    @property
    def unit_word(self):
        return {"day": _("day"), "hour": _("hour"), "month": _("month")}[self.rate_unit]

    @property
    def is_listed(self):
        company = self.company
        return (self.status == self.Status.APPROVED and self.is_published and not self.is_removed
                and company.status == "verified" and company.user.is_active)

    @property
    def listing_state(self):
        """(label, badge) shown to the provider and administrators."""
        if self.is_removed:
            return _("Removed"), "bad"
        if self.status == self.Status.REJECTED:
            return _("Rejected"), "bad"
        if not self.company.is_verified:
            return _("Draft until the company is verified"), ""
        if self.status == self.Status.PENDING:
            return _("Waiting for approval"), "mid"
        if not self.is_published:
            return _("Hidden"), ""
        return _("Published"), "ok"

    @property
    def availability_class(self):
        return {"available": "ok", "limited": "mid", "unavailable": "no"}[self.availability]

    @property
    def place(self):
        return self.location or self.company.location

    @property
    def capacity_display(self):
        if self.capacity_text:
            return self.capacity_text
        number = format(self.capacity.normalize(), "f") if self.capacity is not None else ""
        return f"{number} {self.capacity_unit}".strip()

    @property
    def share_display(self):
        return format(self.share_pct.normalize(), "f") if self.share_pct is not None else ""

    def gallery(self):
        """[(url, alt)] of the uploaded photos, else the bundled photo."""
        photos = [(p.image.url, self.name) for p in self.photos.all()]
        if not photos and self.stock_photo:
            photos = [(stock_url(self.stock_photo), self.name)]
        return photos

    @property
    def photo_url(self):
        first = next(iter(self.photos.all()), None)
        if first:
            return first.image.url
        return stock_url(self.stock_photo)

    @property
    def photo_credit(self):
        """Credit for the bundled photo when that is the picture shown."""
        if self.stock_photo and not self.photos.exists():
            return stock_credit(self.stock_photo)
        return None


def photo_path(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    return f"machines/{instance.machine_id}/{uuid.uuid4().hex}.{ext[:5]}"


class MachinePhoto(models.Model):
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to=photo_path)
    order = models.PositiveSmallIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "pk"]


class Block(models.Model):
    """Dates the provider has closed: maintenance or the factory's own use."""

    class Reason(models.TextChoices):
        MAINTENANCE = "maintenance", _("Maintenance")
        PERSONAL = "personal", _("Personal use")

    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name="blocks")
    start = models.DateField(_("Start Date"))
    end = models.DateField(_("End Date"))
    reason = models.CharField(_("Reason"), max_length=12, choices=Reason.choices, default=Reason.MAINTENANCE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start"]
        constraints = [models.CheckConstraint(condition=Q(end__gte=F("start")), name="block_end_after_start")]

    def __str__(self):
        return f"{self.machine} {self.start}–{self.end}"


class MaintenanceRecord(models.Model):
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name="maintenance")
    date = models.DateField(_("Date"))
    description = models.CharField(_("Description"), max_length=300)
    cost = models.BigIntegerField(_("Cost (BDT)"), default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-pk"]


class SavedMachine(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_machines")
    machine = models.ForeignKey(Machine, on_delete=models.CASCADE, related_name="saved_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "machine"], name="saved_machine_once")]
