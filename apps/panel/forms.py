from django import forms
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User
from apps.accounts.phone import normalize_bd_mobile
from apps.content.models import SiteSettings

MAX_PICTURE = 3 * 1024 * 1024


def widget_for(field, **kwargs):
    """Form fields in the panel's look: short text areas, searchable selects."""
    formfield = field.formfield(**kwargs)
    if formfield is None:
        return None
    if isinstance(formfield.widget, forms.Textarea):
        formfield.widget.attrs["rows"] = 3
    elif isinstance(formfield.widget, forms.Select) and not isinstance(formfield.widget, forms.RadioSelect):
        formfield.widget.attrs["class"] = "select2"
    if field.name.endswith("_bn"):
        formfield.widget.attrs["lang"] = "bn"
    return formfield


class PanelForm(forms.ModelForm):
    """Base for the content and catalog forms."""

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        image = getattr(photo, "image", None)  # only a new upload has this
        if image is not None:
            if photo.size > MAX_PICTURE:
                raise forms.ValidationError(_("The picture is larger than 3 MB."))
            if image.format not in ("JPEG", "PNG", "WEBP"):
                raise forms.ValidationError(_("Upload a JPG, PNG or WebP picture."))
        return photo


class SiteSettingsForm(PanelForm):
    # As in the prototype's Platform settings: a Yes / No choice.
    machines_need_approval = forms.TypedChoiceField(
        label=SiteSettings._meta.get_field("machines_need_approval").verbose_name,
        help_text=SiteSettings._meta.get_field("machines_need_approval").help_text,
        choices=[(True, _("Yes")), (False, _("No"))], coerce=lambda value: value in (True, "True"))

    class Meta:
        model = SiteSettings
        exclude = ["updated_at"]
        formfield_callback = widget_for

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cancellation_policy"].required = True


class UserCreateForm(forms.ModelForm):
    """An administrator opens an account for someone. The person gets an email
    link to choose their own password; nobody types it for them."""

    email_verified = forms.BooleanField(label=_("Email address already confirmed"), required=False)
    send_link = forms.BooleanField(label=_("Email a link to set a password"), required=False, initial=True)

    class Meta:
        model = User
        fields = ["name", "email", "phone", "role"]
        widgets = {"role": forms.Select(attrs={"class": "select2"}),
                   "phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "01712345678"})}

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        taken = User.objects.filter(email__iexact=email)
        if self.instance.pk:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(_("An account with this email already exists."))
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get("phone")
        return normalize_bd_mobile(phone) if phone else ""

    def save(self, commit=True):
        user = super().save(commit=False)
        if not user.pk:
            user.set_unusable_password()
        if self.cleaned_data.get("email_verified") and not user.email_verified_at:
            user.email_verified_at = timezone.now()
        if commit:
            user.save()
        return user


class UserEditForm(UserCreateForm):
    phone_verified = forms.BooleanField(label=_("Phone number confirmed"), required=False)
    is_active = forms.BooleanField(label=_("Can sign in (not suspended)"), required=False)

    class Meta(UserCreateForm.Meta):
        fields = ["name", "email", "phone", "role"]

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        del self.fields["send_link"]
        self.actor = actor
        user = self.instance
        self.fields["email_verified"].label = _("Email address confirmed")
        self.initial.update(email_verified=user.email_verified, phone_verified=user.phone_verified,
                            is_active=user.is_active)
        if user.pk == getattr(actor, "pk", None):
            # Nobody can lock themselves out by accident.
            self.fields["role"].disabled = True
            self.fields["is_active"].disabled = True

    def clean_role(self):
        role = self.cleaned_data["role"]
        user = self.instance
        if role == user.role:
            return role
        if role == User.Role.ADMIN and hasattr(user, "company"):
            raise forms.ValidationError(_("This person has a company. Only providers and renters have companies."))
        if user.role == User.Role.ADMIN and not other_admins(user).exists():
            raise forms.ValidationError(_("This is the only active administrator."))
        return role

    def clean_is_active(self):
        active = self.cleaned_data.get("is_active")
        user = self.instance
        if not active and user.role == User.Role.ADMIN and not other_admins(user).exists():
            raise forms.ValidationError(_("This is the only active administrator."))
        return active

    def save(self, commit=True):
        user = super().save(commit=False)
        now = timezone.now()
        user.email_verified_at = (user.email_verified_at or now) if self.cleaned_data["email_verified"] else None
        if "phone" in self.changed_data and not self.cleaned_data["phone_verified"]:
            user.phone_verified_at = None
        else:
            user.phone_verified_at = (user.phone_verified_at or now) if self.cleaned_data["phone_verified"] else None
        if not self.fields["is_active"].disabled:
            user.is_active = self.cleaned_data["is_active"]
        if commit:
            user.save()
        return user


def other_admins(user):
    return User.objects.filter(role=User.Role.ADMIN, is_active=True).filter(~Q(pk=user.pk))
