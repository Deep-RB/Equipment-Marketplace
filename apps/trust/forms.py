from django import forms
from django.utils.functional import lazy
from django.utils.translation import gettext_lazy as _

from apps.core.templatetags.makron import num

from apps.companies.forms import MAX_DOCUMENT, SIGNATURES

from .models import SCORES, Dispute, Review, score_labels

STARS = [("", "—"), *[(str(n), lazy(num, str)(n)) for n in (5, 4, 3, 2, 1)]]  # Bangla digits on Bangla pages


class ReviewForm(forms.ModelForm):
    """The prototype's scoreFields(): five 1–5 scores and a written review."""

    class Meta:
        model = Review
        fields = [*SCORES, "body"]
        widgets = {**{name: forms.Select(choices=STARS) for name in SCORES},
                   "body": forms.Textarea(attrs={"rows": 3, "maxlength": 1000})}

    def __init__(self, *args, by_provider=False, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label in zip(SCORES, score_labels(by_provider)):
            self.fields[name].label = label


class DisputeForm(forms.ModelForm):
    """Report a dispute (request.tsx) or, after payment, ask for a cancellation."""
    evidence = forms.FileField(label=_("Evidence Upload"), required=False,
                               help_text=_("PDF, PNG or JPG, up to 5 MB"),
                               widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.png,.jpg,.jpeg"}))

    class Meta:
        model = Dispute
        fields = ["category", "details"]
        widgets = {"details": forms.Textarea(attrs={"rows": 3, "maxlength": 2000})}

    def __init__(self, *args, cancellation=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.content_type = ""
        if cancellation:
            self.fields["category"].initial = Dispute.Category.CANCELLATION
            self.fields["category"].widget = forms.HiddenInput()
            self.fields["details"].label = _("Cancellation reason")
            del self.fields["evidence"]
        else:
            self.fields["category"].choices = [c for c in Dispute.Category.choices
                                               if c[0] != Dispute.Category.CANCELLATION]

    def clean_evidence(self):
        upload = self.cleaned_data.get("evidence")
        if not upload:
            return None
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


class DecisionForm(forms.ModelForm):
    """The administrator's decision on a dispute (admin.tsx: disputes)."""
    cancel_booking = forms.BooleanField(label=_("Cancel the booking"), required=False)

    class Meta:
        model = Dispute
        fields = ["status", "refund", "resolution"]
        widgets = {"resolution": forms.Textarea(attrs={"rows": 3, "maxlength": 2000})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [c for c in Dispute.Status.choices if c[0] != Dispute.Status.OPEN]
        self.fields["resolution"].required = True
        if self.instance.status == Dispute.Status.OPEN:
            self.initial["status"] = Dispute.Status.UNDER_REVIEW
        if self.instance.rental.status not in self.instance.rental.BLOCKING:
            del self.fields["cancel_booking"]
