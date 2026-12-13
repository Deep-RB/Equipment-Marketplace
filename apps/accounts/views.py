from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import codes, throttle
from .demo import DEMO_ACCOUNTS
from .forms import SIGNUP_ROLES, CodeForm, LoginForm, ProfileForm, SignUpForm
from .models import User
from .sms import sms_enabled
from apps.core.views import banner_for

BACKEND = "django.contrib.auth.backends.ModelBackend"


def _safe_next(request, default):
    target = request.POST.get("next") or request.GET.get("next")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()},
                                                  require_https=request.is_secure()):
        return target
    return default


def login_view(request):
    if request.user.is_authenticated:
        return redirect(_safe_next(request, request.user.home_url))
    form = LoginForm(request, data=request.POST or None)
    blocked = None
    if request.method == "POST":
        email, ip = (request.POST.get("email") or "").strip().lower(), throttle.client_ip(request)
        if throttle.is_blocked(email, ip):
            # Do not even check the password while blocked.
            form = LoginForm(request, initial={"email": email})
            blocked = _("Too many failed attempts. Try again in 15 minutes.")
        elif form.is_valid():
            throttle.clear(email)
            login(request, form.user, backend=BACKEND)
            return redirect(_safe_next(request, form.user.home_url))
        elif form.has_error("__all__", "invalid"):
            throttle.record_failure(email, ip)
    return render(request, "accounts/login.html", {
        "form": form,
        "blocked": blocked,
        "banner": banner_for("login"),
        "next": _safe_next(request, ""),
        "demo_accounts": [(role, label, who) for role, (_e, _n, label, who) in DEMO_ACCOUNTS.items()]
        if settings.DEMO_MODE else [],
    })


def register_view(request):
    if request.user.is_authenticated:
        return redirect(request.user.home_url)
    initial = {"role": request.GET.get("role")} if request.GET.get("role") in {"provider", "renter"} else {}
    form = SignUpForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend=BACKEND)
        try:
            codes.issue(user, codes.EMAIL)
            messages.success(request, _("Account created. We sent a code to %(email)s.") % {"email": user.email})
        except codes.CodeError as error:
            messages.success(request, _("Account created"))
            messages.error(request, str(error))
        return redirect("accounts:verify")
    roles = [{"value": k, "label": label, "help": help_text} for k, label, help_text in SIGNUP_ROLES]
    return render(request, "accounts/register.html", {
        "form": form, "roles": roles, "banner": banner_for("register"),
    })


@login_required
def verify_view(request):
    """Verify the email address and (when SMS is set up) the phone number with one-time codes."""
    user = request.user
    forms = {codes.EMAIL: CodeForm(prefix="email"), codes.PHONE: CodeForm(prefix="phone")}
    if request.method == "POST":
        channel, action = request.POST.get("channel"), request.POST.get("action")
        if channel not in forms or action not in {"send", "confirm"}:
            return redirect("accounts:verify")
        try:
            if action == "send":
                target = codes.issue(user, channel)
                messages.success(request, _("We sent a new code to %(target)s.") % {"target": target})
                return redirect("accounts:verify")
            form = CodeForm(request.POST, prefix=channel)
            forms[channel] = form
            if form.is_valid():
                codes.confirm(user, channel, form.cleaned_data["code"])
                messages.success(request, _("Email verified") if channel == codes.EMAIL else _("Phone number verified"))
                return redirect("accounts:verify")
        except codes.CodeError as error:
            if action == "send":
                messages.error(request, str(error))
                return redirect("accounts:verify")
            forms[channel].add_error("code", str(error))
    return render(request, "accounts/verify.html", {
        "email_form": forms[codes.EMAIL],
        "phone_form": forms[codes.PHONE],
        "sms_enabled": sms_enabled(),
        "email_wait": codes.seconds_until_resend(user, codes.EMAIL),
        "phone_wait": codes.seconds_until_resend(user, codes.PHONE),
        "space": user.space,
    })


def settings_section(request, space):
    """Account settings inside a workspace: name and phone, then password."""
    user = request.user
    profile_form = ProfileForm(instance=user)
    password_form = PasswordChangeForm(user)
    if request.method == "POST":
        if request.POST.get("form") == "profile":
            profile_form = ProfileForm(request.POST, instance=user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, _("Settings saved"))
                return redirect(reverse(f"workspace:{space}", args=["settings"]))
        elif request.POST.get("form") == "password" and not user.is_demo:
            password_form = PasswordChangeForm(user, request.POST)
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)
                messages.success(request, _("Password updated"))
                return redirect(reverse(f"workspace:{space}", args=["settings"]))
    return {"profile_form": profile_form, "password_form": password_form}


@require_POST
def demo_login(request):
    """One-tap sign-in to a sample account. Exists only when DEMO_MODE is on."""
    if not settings.DEMO_MODE:
        raise Http404
    account = DEMO_ACCOUNTS.get(request.POST.get("role"))
    user = account and User.objects.filter(email=account[0], is_demo=True, is_active=True).first()
    if not user:
        messages.error(request, _("Demo account not found. Run: python manage.py seed_demo"))
        return redirect("accounts:login")
    login(request, user, backend=BACKEND)
    return redirect(user.home_url)
