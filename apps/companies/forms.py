import re

from django import forms
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Industry

from .models import Company, Document

MAX_LOGO = 2 * 1024 * 1024
MAX_DOCUMENT = 5 * 1024 * 1024
# What a document upload may be: the first bytes decide, not the file name.
SIGNATURES = (
    (b"%PDF-", "application/pdf", ("pdf",)),
    (b"\x89PNG\r\n\x1a\n", "image/png", ("png",)),
    (b"\xff\xd8\xff", "image/jpeg", ("jpg", "jpeg")),
)


class CompanyForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = ["name", "industry", "business_category", "reg_no", "license_no", "caab_applicable", "caab_no",
                  "address", "division", "district", "city", "contact", "phone", "email", "website", "founded",
                  "specializations", "description", "logo"]
        widgets = {
            "industry": forms.Select(attrs={"class": "select2"}),
            "division": forms.Select(attrs={"class": "select2"}),
            "specializations": forms.Textarea(attrs={"rows": 3}),
            "description": forms.Textarea(attrs={"rows": 4}),
            "logo": forms.ClearableFileInput(attrs={"accept": ".png,.jpg,.jpeg"}),
            "phone": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel"}),
            "website": forms.URLInput(attrs={"placeholder": "https://"}),
        }
        help_texts = {
            "caab_applicable": _("CAAB means Civil Aviation Authority of Bangladesh. Choose Yes only if the law "
                                 "requires your company or activity to hold a CAAB number, for example "
                                 "aviation-related work. If unsure, ask your legal adviser."),
            "logo": _("PNG or JPG, up to 2 MB."),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        industry = self.fields["industry"]
        industry.queryset = Industry.objects.filter(Q(is_active=True) | Q(pk=self.instance.industry_id or 0))
        industry.empty_label = _("Choose…")
        self.fields["caab_applicable"].choices = [("", _("Choose…")), *Company.Caab.choices]
        self.fields["caab_applicable"].widget.attrs["data-caab"] = "caab-no-field"
        self.fields["division"].choices = [("", "—"), *self.fields["division"].choices[1:]]
        self.fields["founded"].widget.attrs.update(min=1900, max=timezone.localdate().year)

    def clean_reg_no(self):
        value = " ".join(self.cleaned_data["reg_no"].split())
        if len(value) < 3:
            raise forms.ValidationError(_("Enter a valid company registration number."))
        taken = Company.objects.annotate(r=Lower("reg_no")).filter(r=value.lower())
        if self.instance.pk:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(_("This registration number is already used by another company."))
        return value

    def clean_phone(self):
        value = self.cleaned_data["phone"].strip()
        digits = re.sub(r"\D", "", value)
        if not re.fullmatch(r"\+?[\d\s\-().]+", value) or not 7 <= len(digits) <= 15:
            raise forms.ValidationError(_("Enter a valid phone number (7 to 15 digits)."))
        return value

    def clean_founded(self):
        year = self.cleaned_data.get("founded")
        if year and not 1900 <= year <= timezone.localdate().year:
            raise forms.ValidationError(_("Enter a year between 1900 and this year."))
        return year

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        image = getattr(logo, "image", None)  # set only for a new upload
        if image is not None:
            if logo.size > MAX_LOGO:
                raise forms.ValidationError(_("The logo is larger than 2 MB."))
            if image.format not in ("PNG", "JPEG"):
                raise forms.ValidationError(_("Upload a PNG or JPG image."))
        return logo

    def clean(self):
        data = super().clean()
        if data.get("caab_applicable") == Company.Caab.YES:
            number = (data.get("caab_no") or "").strip()
            if len(number) < 3:
                self.add_error("caab_no", _("Enter a valid CAAB number."))
            data["caab_no"] = number
        elif data.get("caab_applicable") == Company.Caab.NO:
            data["caab_no"] = ""
        return data


class RequirementsForm(forms.Form):
    """A renter's production needs. Stored as JSON on the company."""

    product = forms.CharField(label=_("What product do you manufacture?"), max_length=200, required=False)
    category = forms.CharField(label=_("Product Category"), max_length=120, required=False)
    machine = forms.CharField(label=_("Required Machine"), max_length=200, required=False)
    quantity = forms.CharField(label=_("Production Quantity"), max_length=120, required=False)
    capacity = forms.CharField(label=_("Required Production Capacity"), max_length=120, required=False)
    location = forms.CharField(label=_("Preferred Location"), max_length=120, required=False)
    duration = forms.CharField(label=_("Required Rental Duration"), max_length=120, required=False)
    start = forms.DateField(label=_("Preferred Start Date"), required=False,
                            widget=forms.DateInput(attrs={"type": "date"}))
    budget = forms.IntegerField(label=_("Budget (BDT)"), min_value=0, max_value=10**12, required=False)
    specs = forms.CharField(label=_("Product Specifications"), max_length=2000, required=False,
                            widget=forms.Textarea(attrs={"rows": 3}))

    def as_json(self):
        data = {}
        for key, value in self.cleaned_data.items():
            if value in (None, ""):
                continue
            data[key] = value.isoformat() if hasattr(value, "isoformat") else value
        return data


class DocumentForm(forms.Form):
    doc_type = forms.ChoiceField(label=_("Document type"), choices=Document.Type.choices)
    file = forms.FileField(label=_("Choose file (PDF, PNG or JPG, up to 5 MB)"),
                           widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.png,.jpg,.jpeg"}))

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > MAX_DOCUMENT:
            raise forms.ValidationError(_("The file is larger than 5 MB."))
        head = upload.read(8)
        upload.seek(0)
        ext = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
        for magic, content_type, extensions in SIGNATURES:
            if head.startswith(magic) and ext in extensions:
                self.content_type = content_type
                return upload
        raise forms.ValidationError(_("Upload a PDF, PNG or JPG file."))


class NoteForm(forms.Form):
    note = forms.CharField(max_length=2000, required=False, widget=forms.Textarea(attrs={"rows": 3}))
