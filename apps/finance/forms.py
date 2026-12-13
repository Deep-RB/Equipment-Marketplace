from datetime import timedelta
from decimal import Decimal

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.machines.forms import TakaField, date_input
from apps.machines.models import Machine

PERIOD_DAYS = 90      # the default period: the last 90 days, as the prototype
MAX_PERIOD_DAYS = 1101


class PeriodForm(forms.Form):
    start = forms.DateField(label=_("From"), required=False, widget=date_input())
    end = forms.DateField(label=_("To"), required=False, widget=date_input())

    def clean(self):
        data = super().clean()
        end = data.get("end") or timezone.localdate()
        start = data.get("start") or end - timedelta(days=PERIOD_DAYS - 1)
        if start > end or (end - start).days >= MAX_PERIOD_DAYS:
            raise forms.ValidationError(_("Choose a valid date range"))
        data["start"], data["end"] = start, end
        return data


class AssetForm(forms.ModelForm):
    """The prototype's "Update asset information" (dash.tsx: Depreciation)."""
    price = TakaField(label=_("Original Purchase Price (BDT)"))
    salvage = TakaField(label=_("Estimated Salvage Value (BDT)"), min_value=0)
    life_years = forms.DecimalField(label=_("Expected Useful Life (Years)"), min_value=Decimal("0.1"),
                                    max_value=Decimal(100), max_digits=4, decimal_places=1,
                                    widget=forms.NumberInput(attrs={"step": "0.1", "inputmode": "decimal"}))
    condition = forms.ChoiceField(label=_("Current Machine Condition"), choices=Machine.Condition.choices)

    class Meta:
        model = Machine
        fields = ["price", "purchase_date", "life_years", "salvage", "condition"]
        widgets = {"purchase_date": date_input()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["purchase_date"].required = True
        if self.instance.life_years is not None:
            self.initial["life_years"] = format(self.instance.life_years.normalize(), "f")

    def clean_purchase_date(self):
        value = self.cleaned_data["purchase_date"]
        if value > timezone.localdate():
            raise forms.ValidationError(_("This date cannot be in the future."))
        return value

    def clean(self):
        data = super().clean()
        if data.get("price") and data.get("salvage") is not None and data["salvage"] > data["price"]:
            self.add_error("salvage", _("The salvage value cannot be more than the purchase price."))
        return data


class SuggestForm(forms.Form):
    """The prototype's Rental Price Suggestion inputs."""
    annual_dep = TakaField(label=_("Annual depreciation (BDT)"), min_value=0)
    annual_maint = TakaField(label=_("Annual maintenance cost (BDT)"), min_value=0)
    rental_days = forms.IntegerField(label=_("Expected rented days per year"), min_value=1, max_value=366)
    power_day = TakaField(label=_("Electricity / operating cost per day (BDT)"), min_value=0)
    operator_day = TakaField(label=_("Operator cost per day (BDT)"), min_value=0)
    margin = forms.DecimalField(label=_("Desired profit margin (%)"), min_value=0, max_value=1000, decimal_places=2,
                                widget=forms.NumberInput(attrs={"step": "any", "inputmode": "decimal"}))

