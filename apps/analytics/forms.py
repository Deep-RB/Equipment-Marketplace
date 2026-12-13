from decimal import Decimal

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.machines.forms import TakaField
from apps.machines.models import Machine


class TermsForm(forms.ModelForm):
    """The prototype's Adjust Terms (owner.tsx: AdjustTerms) on Asset Utilization."""
    rate = TakaField(label=_("Rental price (BDT)"), required=False)
    share_pct = forms.DecimalField(label=_("Preferred owner share (%)"), required=False, max_digits=5, decimal_places=2,
                                   widget=forms.NumberInput(attrs={"step": "any", "inputmode": "decimal"}))

    class Meta:
        model = Machine
        fields = ["availability", "rate", "min_days", "partner_on", "share_pct"]
        labels = {"min_days": _("Minimum rental period (days)"), "partner_on": _("Offer as a production partnership")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        machine = self.instance
        if machine.fixed_on:
            self.fields["rate"].required = True
            self.fields["rate"].help_text = _("per %(unit)s") % {"unit": machine.unit_word}
        else:
            del self.fields["rate"]
        self.fields["partner_on"].widget.attrs["data-shows"] = f"terms-share-{machine.pk}"
        self.fields["min_days"].min_value = 1
        self.fields["min_days"].widget.attrs["min"] = 1
        if machine.share_pct is not None:
            self.initial["share_pct"] = format(machine.share_pct.normalize(), "f")
        elif not machine.partner_on:
            self.initial["share_pct"] = 25

    def clean_min_days(self):
        value = self.cleaned_data["min_days"]
        if value < 1:
            raise forms.ValidationError(_("Enter a number above zero."))
        if value > self.instance.max_days:
            raise forms.ValidationError(_("Minimum duration cannot exceed maximum duration."))
        return value

    def clean(self):
        data = super().clean()
        partner = data.get("partner_on")
        if not partner and not self.instance.fixed_on:
            self.add_error("partner_on", _("Enable fixed rental, production partnership or both."))
        if partner:
            pct = data.get("share_pct")
            if pct is None or not Decimal(0) < pct < Decimal(100):
                self.add_error("share_pct", _("Owner share must be between 0 and 100%."))
        else:
            data["share_pct"] = None
        return data

    def save(self, commit=True):
        machine = super().save(commit=False)
        if machine.partner_on and not machine.share_model:
            machine.share_model = Machine.Share.EITHER
        if not machine.partner_on:
            machine.share_model = ""
        return machine
