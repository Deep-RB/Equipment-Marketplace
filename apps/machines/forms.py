from datetime import date
from decimal import Decimal, InvalidOperation

from django import forms
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Category, Industry

from .models import MAX_PHOTOS, STANDARD_TERMS, Block, MaintenanceRecord, Machine

MAX_PHOTO_SIZE = 5 * 1024 * 1024


class TakaField(forms.DecimalField):
    """An amount typed in taka (up to 2 decimals) and stored in paisa."""

    def __init__(self, **kwargs):
        kwargs.setdefault("min_value", Decimal("0.01"))
        super().__init__(max_digits=14, decimal_places=2, **kwargs)
        self.widget.attrs.update({"inputmode": "decimal", "step": "0.01"})

    def prepare_value(self, value):
        if isinstance(value, int):  # a stored value in paisa
            return format(Decimal(value) / 100, "f").rstrip("0").rstrip(".") if value % 100 else str(value // 100)
        return value

    def clean(self, value):
        amount = super().clean(value)
        return None if amount is None else int((amount * 100).to_integral_value())


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleImageInput(attrs={"accept": ".jpg,.jpeg,.png,.webp"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        files = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        out = []
        for f in files:
            image = super().clean(f, initial)
            if image.size > MAX_PHOTO_SIZE:
                raise forms.ValidationError(_("Each photo must be 5 MB or smaller."))
            if getattr(image, "image", None) is not None and image.image.format not in ("JPEG", "PNG", "WEBP"):
                raise forms.ValidationError(_("Upload a JPG, PNG or WebP picture."))
            out.append(image)
        return out


def grouped_categories(current=None):
    """Machine types grouped under their industry, for a select box."""
    query = Q(is_active=True, industry__is_active=True)
    if current:
        query |= Q(pk=current)
    categories = Category.objects.filter(query).select_related("industry")
    groups = {}
    for c in categories:
        groups.setdefault(c.industry, []).append((c.pk, c.label))
    return categories, [(industry.label, items) for industry, items in groups.items()]


def date_input():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class MachineForm(forms.ModelForm):
    rate = TakaField(label=_("Rental price (BDT)"), required=False)
    price = TakaField(label=_("Original Purchase Price (BDT)"), required=False)
    salvage = TakaField(label=_("Estimated Salvage Value (BDT)"), required=False, min_value=0)
    new_photos = MultipleImageField(label=_("Machine Photos"), required=False,
                                    help_text=_("JPG, PNG or WebP, up to 5 MB each, at most 6 photos."))
    remove_photos = forms.MultipleChoiceField(label=_("Remove photos"), required=False,
                                              widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Machine
        fields = ["name", "category", "brand", "model_no", "year", "location", "description", "function",
                  "capacity", "capacity_unit", "capacity_text", "condition", "last_service", "power", "operator",
                  "safety", "inspection", "specs", "requirements",
                  "fixed_on", "rate", "rate_unit", "partner_on", "share_model", "share_pct",
                  "min_days", "max_days", "availability", "mode", "stock_photo",
                  "purchase_date", "price", "salvage", "life_years",
                  "t_operator", "t_transport", "t_maintenance", "t_damage", "t_return"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "specs": forms.Textarea(attrs={"rows": 3}),
            "requirements": forms.Textarea(attrs={"rows": 3}),
            "last_service": date_input(),
            "purchase_date": date_input(),
        }

    def __init__(self, *args, company=None, **kwargs):
        super().__init__(*args, **kwargs)
        current = self.instance.category_id if self.instance.pk else None
        queryset, groups = grouped_categories(current)
        field = self.fields["category"]
        field.queryset = queryset
        field.choices = [("", _("Choose…")), *groups]
        field.widget.attrs["class"] = "select2"
        self.fields["mode"].choices = [("onsite", _("On-site (your factory)")),
                                       ("offsite", _("Off-site (renter's factory)")), ("both", _("Both"))]
        self.fields["share_model"].choices = [("", _("Choose…")), ("either", _("Revenue or profit share")),
                                              ("revenue", _("Revenue share only")), ("profit", _("Profit share only"))]
        self.fields["stock_photo"].widget = forms.RadioSelect(choices=[("", _("No bundled photo")),
                                                                       *Machine._meta.get_field("stock_photo").choices])
        self.fields["year"].widget.attrs.update({"min": 1950, "max": timezone.localdate().year})
        for name in ("min_days", "max_days", "capacity", "share_pct", "life_years"):
            self.fields[name].widget.attrs["inputmode"] = "decimal"
        for name in STANDARD_TERMS:
            if name in self.fields:
                self.fields[name].required = False
                self.fields[name].help_text = _("Leave empty to use the standard term.")
        if self.instance.pk:
            self.fields["remove_photos"].choices = [(str(p.pk), p.image.url) for p in self.instance.photos.all()]
        else:
            del self.fields["remove_photos"]
            if company and not self.is_bound:
                self.initial.setdefault("location", ", ".join(p for p in (company.city, company.district) if p))

    def clean_year(self):
        year = self.cleaned_data.get("year")
        if year and not 1950 <= year <= timezone.localdate().year:
            raise forms.ValidationError(_("Enter a year between 1950 and this year."))
        return year

    def _not_future(self, name):
        value = self.cleaned_data.get(name)
        if value and value > timezone.localdate():
            raise forms.ValidationError(_("This date cannot be in the future."))
        return value

    def clean_last_service(self):
        return self._not_future("last_service")

    def clean_purchase_date(self):
        return self._not_future("purchase_date")

    def clean(self):
        data = super().clean()
        fixed, partner = data.get("fixed_on"), data.get("partner_on")
        if not fixed and not partner:
            raise forms.ValidationError(_("Enable fixed rental, production partnership or both."))
        if fixed and not data.get("rate"):
            self.add_error("rate", _("Enter the rental price in BDT."))
        if not fixed:
            data["rate"] = None
        if partner:
            if not data.get("share_model"):
                self.add_error("share_model", _("Choose the sharing model you accept."))
            pct = data.get("share_pct")
            if pct is None or not Decimal(0) < pct < Decimal(100):
                self.add_error("share_pct", _("Owner share must be between 0 and 100%."))
        else:
            data["share_model"], data["share_pct"] = "", None
        low, high = data.get("min_days"), data.get("max_days")
        if low and high and low > high:
            self.add_error("min_days", _("Minimum duration cannot exceed maximum duration."))
        if data.get("price") or data.get("purchase_date"):
            for name in ("price", "purchase_date", "life_years"):
                if not data.get(name) and name not in self.errors:
                    self.add_error(name, _("Needed when you give asset details."))
            if data.get("price") and data.get("salvage") and data["salvage"] > data["price"]:
                self.add_error("salvage", _("The salvage value cannot be more than the purchase price."))
        if data.get("life_years") is not None and data["life_years"] <= 0:
            self.add_error("life_years", _("Enter a number above zero."))
        for name, standard in STANDARD_TERMS.items():
            if name in self.fields and not (data.get(name) or "").strip():
                data[name] = standard
        keep = len(self.fields["remove_photos"].choices) - len(data.get("remove_photos") or []) \
            if "remove_photos" in self.fields else 0
        if keep + len(data.get("new_photos") or []) > MAX_PHOTOS:
            self.add_error("new_photos", _("A listing can have at most 6 photos."))
        return data


class BlockForm(forms.ModelForm):
    class Meta:
        model = Block
        fields = ["start", "end", "reason"]
        widgets = {"start": date_input(), "end": date_input()}

    def __init__(self, *args, machine=None, **kwargs):
        self.machine = machine
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        start, end = data.get("start"), data.get("end")
        if start and end:
            if end < start:
                self.add_error("end", _("End date must be on or after start date."))
            elif start < timezone.localdate():
                self.add_error("start", _("Choose today or a later date."))
            elif Block.objects.filter(machine=self.machine, start__lte=end, end__gte=start).exists() or \
                    self.machine.rentals.filter(status__in=("confirmed", "active"), start__lte=end, end__gte=start).exists():
                raise forms.ValidationError(_("These dates already have a booking or block."))
        return data


class MaintenanceForm(forms.ModelForm):
    cost = TakaField(label=_("Cost (BDT)"), required=False, min_value=0)

    class Meta:
        model = MaintenanceRecord
        fields = ["machine", "date", "description", "cost"]
        widgets = {"date": date_input()}

    def __init__(self, *args, machines=None, **kwargs):
        super().__init__(*args, **kwargs)
        if machines is None:
            del self.fields["machine"]
        else:
            self.fields["machine"].queryset = machines
            self.fields["machine"].widget.attrs["class"] = "select2"
            self.fields["machine"].empty_label = _("Choose…")

    def clean_date(self):
        value = self.cleaned_data.get("date")
        if value and value > timezone.localdate():
            raise forms.ValidationError(_("This date cannot be in the future."))
        return value

    def clean_cost(self):
        return self.cleaned_data.get("cost") or 0


SORTS = [("recommended", _("Recommended")), ("low", _("Price: Low to High")), ("high", _("Price: High to Low")),
         ("recent", _("Recently Added")), ("rating", _("Highest Rated"))]


class ExploreForm(forms.Form):
    """Marketplace filters (sent in the address, so a search can be shared)."""

    q = forms.CharField(label=_("Search name, maker, model, place"), required=False, max_length=100)
    industry = forms.ModelChoiceField(label=_("Industry"), required=False, queryset=Industry.objects.none(),
                                      empty_label=_("All industries"))
    category = forms.ModelChoiceField(label=_("Machine Type"), required=False, queryset=Category.objects.none())
    location = forms.CharField(label=_("City or district"), required=False, max_length=60)
    availability = forms.ChoiceField(label=_("Availability"), required=False,
                                     choices=[("", _("Any")), *Machine.Availability.choices])
    access = forms.ChoiceField(label=_("Access model"), required=False,
                               choices=[("", _("Any")), ("fixed", _("Fixed rental")),
                                        ("partner", _("Production partnership"))])
    min = forms.DecimalField(label=_("Minimum price per day (BDT)"), required=False, min_value=0, max_digits=12,
                             decimal_places=2)
    max = forms.DecimalField(label=_("Maximum price per day (BDT)"), required=False, min_value=0, max_digits=12,
                             decimal_places=2)
    capacity = forms.DecimalField(label=_("Minimum capacity"), required=False, min_value=0, max_digits=12,
                                  decimal_places=2)
    condition = forms.ChoiceField(label=_("Condition"), required=False,
                                  choices=[("", _("Any")), *Machine.Condition.choices])
    mode = forms.ChoiceField(label=_("On-site / Off-site"), required=False,
                             choices=[("", _("Any")), ("onsite", _("On-site")), ("offsite", _("Off-site"))])
    start = forms.DateField(label=_("Available from"), required=False, widget=date_input())
    end = forms.DateField(label=_("Available to"), required=False, widget=date_input())
    sort = forms.ChoiceField(label=_("Sort by"), required=False, choices=SORTS)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["industry"].queryset = Industry.objects.filter(is_active=True)
        queryset, groups = grouped_categories()
        self.fields["category"].queryset = queryset
        self.fields["category"].choices = [("", _("All machine types")), *groups]
        for name in ("min", "max", "capacity"):
            self.fields[name].widget.attrs["inputmode"] = "decimal"
        # The sort box sits above the results, outside the filter form.
        self.fields["sort"].widget.attrs.update({"form": "explore-filters", "data-autosubmit": ""})

    @property
    def active(self):
        """How many filters are set (the sort order does not count)."""
        if not self.is_bound:
            return 0
        return sum(1 for name in self.fields if name != "sort" and self.data.get(name))


def parse_day(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def to_paisa(amount):
    try:
        return int((Decimal(amount) * 100).to_integral_value())
    except (InvalidOperation, TypeError):
        return None
