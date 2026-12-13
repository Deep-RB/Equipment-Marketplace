import re

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.machines.forms import TakaField, date_input
from apps.machines.models import Machine

from .models import Rental
from .services import PAYMENT_METHODS, REVISABLE


class RentalForm(forms.ModelForm):
    """The prototype's "Request a Fixed Rental" form (partner.tsx: RentBody)."""

    class Meta:
        model = Rental
        fields = ["start", "end", "mode", "location", "business", "contact", "phone", "usage", "notes"]
        widgets = {"start": date_input(), "end": date_input(),
                   "usage": forms.Textarea(attrs={"rows": 3}), "notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, machine, **kwargs):
        self.machine = machine
        super().__init__(*args, **kwargs)
        today = timezone.localdate().isoformat()
        self.fields["start"].widget.attrs["min"] = today
        self.fields["end"].widget.attrs["min"] = today
        self.fields["phone"].widget.attrs.update(type="tel", autocomplete="tel")
        modes = Rental.Mode.choices
        if machine.mode != Machine.Mode.BOTH:
            modes = [(k, v) for k, v in modes if k == machine.mode]
            self.fields["mode"].initial = machine.mode
        self.fields["mode"].choices = ([] if len(modes) == 1 else [("", _("Choose…"))]) + modes

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not 7 <= len(re.sub(r"\D", "", phone)) <= 15:
            raise forms.ValidationError(_("Enter a valid phone number (7 to 15 digits)."))
        return phone

    def clean(self):
        data = super().clean()
        start, end, m = data.get("start"), data.get("end"), self.machine
        if start and start < timezone.localdate():
            self.add_error("start", _("Start date cannot be in the past."))
        elif start and end:
            if end < start:
                self.add_error("end", _("End date must be on or after start date."))
            else:
                days = (end - start).days + 1
                if not m.min_days <= days <= m.max_days:
                    self.add_error("end", _("Rental duration must be between %(a)s and %(b)s days.")
                                   % {"a": m.min_days, "b": m.max_days})
        return data


class ProposeForm(forms.Form):
    """The provider's counter-offer: other dates or price."""

    start = forms.DateField(label=_("Start Date"), widget=date_input())
    end = forms.DateField(label=_("End Date"), widget=date_input())
    total = TakaField(label=_("Total rental charge (BDT)"), min_value=1)
    note = forms.CharField(label=_("Note"), required=False, max_length=1000, widget=forms.Textarea(attrs={"rows": 2}))


REVISE_LABELS = {
    "transport": _("Transportation Terms"), "operator": _("Operator Responsibility"),
    "maintenance": _("Maintenance Responsibility"), "damage": _("Damage Responsibility"),
    "return": _("Return Conditions"), "additional": _("Additional Conditions"),
}


class ReviseForm(forms.Form):
    """New agreement terms (a new version both companies accept again). Built
    in __init__ because one field is called "return"."""

    def __init__(self, *args, terms=None, **kwargs):
        super().__init__(*args, **kwargs)
        for key in REVISABLE:
            self.fields[key] = forms.CharField(label=REVISE_LABELS[key], required=key != "additional",
                                               max_length=1000, initial=(terms or {}).get(key, ""),
                                               widget=forms.Textarea(attrs={"rows": 2}))


class ReceiveForm(forms.Form):
    method = forms.ChoiceField(label=_("Method"), choices=[(m, _(m)) for m in PAYMENT_METHODS])
    reference = forms.CharField(label=_("Reference (optional)"), required=False, max_length=60)


class ReportForm(forms.Form):
    """A partnership's final production report (the prototype's profit_report)."""

    amount = TakaField(label=_("Profit under the agreed method (BDT)"), min_value=0)
    note = forms.CharField(label=_("Quantity produced and how you worked it out"), required=False, max_length=1000,
                           widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, model="profit", **kwargs):
        super().__init__(*args, **kwargs)
        if model == "revenue":
            self.fields["amount"].label = _("Revenue under the agreed method (BDT)")
