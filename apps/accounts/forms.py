from django import forms
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.forms import PasswordResetForm
from django.utils.translation import gettext_lazy as _

from .models import User
from .phone import normalize_bd_mobile

SIGNUP_ROLES = [
    (User.Role.PROVIDER, _("Machine Provider"), _("I want to rent out a machine.")),
    (User.Role.RENTER, _("Machine Renter"), _("I want to rent a machine.")),
]


class SignUpForm(forms.Form):
    role = forms.ChoiceField(label=_("Choose Your Role"), choices=[(k, label) for k, label, _h in SIGNUP_ROLES],
                             widget=forms.RadioSelect, error_messages={"required": _("Choose your role")})
    name = forms.CharField(label=_("Your name"), max_length=150,
                           widget=forms.TextInput(attrs={"autocomplete": "name"}))
    email = forms.EmailField(label=_("Email"), max_length=254,
                             widget=forms.EmailInput(attrs={"autocomplete": "email"}))
    phone = forms.CharField(label=_("Phone number"), max_length=20,
                            widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel",
                                                          "placeholder": "01712345678"}))
    password = forms.CharField(label=_("Password (8+ characters)"), strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(_("This email is already registered"))
        return email

    def clean_phone(self):
        return normalize_bd_mobile(self.cleaned_data["phone"])

    def clean(self):
        data = super().clean()
        password = data.get("password")
        if password:
            probe = User(email=data.get("email") or "", name=data.get("name") or "")
            try:
                password_validation.validate_password(password, probe)
            except forms.ValidationError as error:
                self.add_error("password", error)
        return data

    def save(self):
        d = self.cleaned_data
        return User.objects.create_user(email=d["email"], password=d["password"], name=d["name"],
                                        phone=d["phone"], role=d["role"])


class LoginForm(forms.Form):
    email = forms.EmailField(label=_("Email"), widget=forms.EmailInput(attrs={"autocomplete": "email", "autofocus": True}))
    password = forms.CharField(label=_("Password"), strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        email, password = (data.get("email") or "").strip().lower(), data.get("password")
        if not email or not password:
            return data
        self.user = authenticate(self.request, email=email, password=password)
        if self.user is None:
            # Tell a suspended person why, but only when the password was right.
            inactive = User.objects.filter(email=email, is_active=False).first()
            if inactive and inactive.check_password(password):
                raise forms.ValidationError(_("This account is suspended"), code="suspended")
            raise forms.ValidationError(_("Incorrect email or password"), code="invalid")
        return data


class CodeForm(forms.Form):
    code = forms.CharField(label=_("Verification code"), max_length=12,
                           widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric",
                                                         "placeholder": "123456"}))


class PreferencesForm(forms.ModelForm):
    """Settings → Notification preferences and Privacy (the prototype's settings.tsx).
    An administrator only gets verification updates."""
    class Meta:
        model = User
        fields = ["notify_requests", "notify_proposals", "notify_verification", "notify_messages", "show_phone"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.is_platform_admin:
            for name in ("notify_requests", "notify_proposals", "notify_messages", "show_phone"):
                del self.fields[name]


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["name", "phone"]
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel", "placeholder": "01712345678"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["phone"].required = True

    def clean_phone(self):
        return normalize_bd_mobile(self.cleaned_data["phone"])

    def save(self, commit=True):
        user = super().save(commit=False)
        if "phone" in self.changed_data:
            user.phone_verified_at = None  # a new number must be verified again
        if commit:
            user.save()
        return user


class ResetForm(PasswordResetForm):
    """Self-service reset is for providers and renters. Administrators reset with manage.py changepassword."""

    def get_users(self, email):
        return (u for u in super().get_users(email) if u.role != User.Role.ADMIN and not u.is_demo)
