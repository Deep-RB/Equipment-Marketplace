import re
from decimal import Decimal

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.machines.forms import TakaField, date_input

from .models import Proposal
from .services import allowed_models

COSTS = ("raw", "labour", "power", "other")


class FiguresMixin:
    """Dates, share and money checks shared by the proposal and its revision
    (the prototype's proposalData())."""

    def clean_costs_and_dates(self, data, model):
        for key in COSTS:
            if data.get(key) is None and key in self.fields:
                data[key] = 0
        start, end = data.get("start"), data.get("end")
        if start and start < timezone.localdate():
            self.add_error("start", _("Start date cannot be in the past."))
        elif start and end and end < start:
            self.add_error("end", _("End date must be on or after start date."))
        pct = data.get("pct")
        if pct is not None and not Decimal(0) < pct < Decimal(100):
            self.add_error("pct", _("Owner share must be between 0 and 100%."))
        revenue = data.get("revenue")
        if model == Proposal.Model.PROFIT and revenue and revenue - sum(data.get(k) or 0 for k in COSTS) <= 0:
            self.add_error(None, _("Estimated direct costs are not below the revenue, so there is no profit to "
                                   "share. Check the figures or choose revenue share"))
        return data


def _money_fields():
    return {
        "revenue": TakaField(label=_("Estimated total project revenue (BDT)")),
        "raw": TakaField(label=_("Raw material cost (BDT)"), required=False, min_value=0),
        "labour": TakaField(label=_("Labour cost (BDT)"), required=False, min_value=0),
        "power": TakaField(label=_("Electricity and operating cost (BDT)"), required=False, min_value=0),
        "other": TakaField(label=_("Other agreed direct costs (BDT)"), required=False, min_value=0),
    }


class ProposalForm(FiguresMixin, forms.ModelForm):
    """The prototype's "Propose a Production Partnership" (partner.tsx: ProposeBody)."""

    pct = forms.DecimalField(label=_("Proposed owner share (%)"), max_digits=5, decimal_places=2,
                             widget=forms.NumberInput(attrs={"step": "0.5", "min": "0.5", "max": "99.5"}))

    class Meta:
        model = Proposal
        fields = ["business", "contact", "phone", "location", "project", "product", "description", "quantity",
                  "unit", "duration", "start", "end", "model", "pct", "revenue", "raw", "labour", "power", "other"]
        widgets = {"start": date_input(), "end": date_input(), "description": forms.Textarea(attrs={"rows": 3}),
                   "model": forms.RadioSelect}

    def __init__(self, *args, machine, **kwargs):
        self.machine = machine
        super().__init__(*args, **kwargs)
        self.fields.update(_money_fields())
        today = timezone.localdate().isoformat()
        self.fields["start"].widget.attrs["min"] = today
        self.fields["end"].widget.attrs["min"] = today
        self.fields["phone"].widget.attrs.update(type="tel", autocomplete="tel")
        self.fields["quantity"].widget.attrs["min"] = 1
        self.fields["quantity"].min_value = 1
        allowed = allowed_models(machine)
        self.fields["model"].choices = [(k, v) for k, v in Proposal.Model.choices if k in allowed]
        self.fields["model"].initial = allowed[0] if len(allowed) == 1 else Proposal.Model.PROFIT
        if machine.share_pct is not None:
            self.fields["pct"].initial = machine.share_display

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not 7 <= len(re.sub(r"\D", "", phone)) <= 15:
            raise forms.ValidationError(_("Enter a valid phone number (7 to 15 digits)."))
        return phone

    def clean_quantity(self):
        quantity = self.cleaned_data["quantity"]
        if quantity is not None and quantity < 1:
            raise forms.ValidationError(_("Enter a production quantity of at least 1."))
        return quantity

    def clean(self):
        data = super().clean()
        return self.clean_costs_and_dates(data, data.get("model"))


class ReviseForm(FiguresMixin, forms.Form):
    """The renter's revision after the owner asked to negotiate (partner.tsx: Revise)."""

    pct = forms.DecimalField(label=_("Proposed owner share (%)"), max_digits=5, decimal_places=2,
                             widget=forms.NumberInput(attrs={"step": "0.5", "min": "0.5", "max": "99.5"}))
    start = forms.DateField(label=_("Expected start date"), widget=date_input())
    end = forms.DateField(label=_("Expected completion date"), widget=date_input())
    note = forms.CharField(label=_("Message to the owner"), required=False, max_length=1000,
                           widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, proposal, **kwargs):
        self.proposal = proposal
        kwargs.setdefault("initial", {"pct": proposal.pct_display, "start": proposal.start, "end": proposal.end,
                                      **{k: getattr(proposal, k) for k in ("revenue", *COSTS)}})
        super().__init__(*args, **kwargs)
        money = _money_fields()
        if proposal.model == Proposal.Model.REVENUE:  # costs do not change a revenue share
            money = {"revenue": money["revenue"]}
        fields = dict(self.fields)
        self.fields.clear()
        self.fields.update(pct=fields["pct"], **money, start=fields["start"], end=fields["end"], note=fields["note"])

    def clean(self):
        data = super().clean()
        data["model"] = self.proposal.model
        for key in COSTS:
            data.setdefault(key, getattr(self.proposal, key))
        return self.clean_costs_and_dates(data, self.proposal.model)
