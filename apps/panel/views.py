"""MAKRON's own admin panel: site content, industries and categories, platform
settings, and opening, editing or closing accounts. Everything Django's
default admin used to do, inside the /admin/ workspace."""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db.models import ProtectedError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.models import User
from apps.catalog.models import Category, Industry
from apps.accounts.views import settings_section as account_forms
from apps.companies import services
from apps.companies.forms import CompanyForm
from apps.companies.models import Company
from apps.content.models import SiteSettings
from apps.workspace.shell import context_for, workspace_view, wrong_role

from .forms import SiteSettingsForm, UserCreateForm, UserEditForm, other_admins
from .registry import CONTENT_TABS, MANAGED


# ---------- workspace sections ----------

def content_section(request, ctx):
    """/admin/content/: the public site's text and pictures, one list per tab."""
    tab = request.GET.get("tab") if request.GET.get("tab") in CONTENT_TABS else CONTENT_TABS[0]
    managed = MANAGED[tab]
    ctx.update(tabs=[MANAGED[k] for k in CONTENT_TABS], tab=tab, managed=managed, rows=managed.rows(),
               uses_datatables=True)
    return render(request, "panel/content.html", ctx)


def catalog_section(request, ctx):
    """/admin/categories/: the prototype's Categories page (add a subcategory to
    an industry, list, remove), with MAKRON's industries list below."""
    errors, posted = {}, {}
    if request.method == "POST" and request.POST.get("action") == "add_category":
        posted = {"industry": request.POST.get("industry", ""), "name": request.POST.get("name", "").strip()[:80]}
        industry = Industry.objects.filter(pk=posted["industry"]).first() if posted["industry"].isdigit() else None
        if industry is None:
            errors["industry"] = _("This field is required.")
        if not posted["name"]:
            errors["name"] = _("This field is required.")
        elif industry and Category.objects.filter(industry=industry, name__iexact=posted["name"]).exists():
            errors["name"] = _("This industry already has that category.")
        if not errors:
            Category.objects.create(industry=industry, name=posted["name"])
            messages.success(request, _("Category added."))
            return redirect(request.path)
    industries = MANAGED["industries"]
    ctx.update(industries=Industry.objects.order_by("order", "name"),
               categories=Category.objects.select_related("industry"),
               industries_managed=industries, industry_rows=industries.rows(),
               errors=errors, posted=posted, uses_datatables=True, uses_select2=True)
    return render(request, "panel/catalog.html", ctx)


def settings_section(request, ctx):
    """/admin/settings/: as in the prototype, the administrator's account
    settings and below them the platform settings."""
    platform_form = SiteSettingsForm(instance=SiteSettings.load())
    if request.method == "POST" and request.POST.get("form") == "platform":
        platform_form = SiteSettingsForm(request.POST, instance=SiteSettings.load())
        if platform_form.is_valid():
            platform_form.save()
            messages.success(request, _("Platform settings saved."))
            return redirect(reverse("workspace:admin", args=["settings"]) + "#platform")
        messages.error(request, _("Please correct the highlighted fields."))
        account = account_forms(request, "admin", bound=False)
    else:
        account = account_forms(request, "admin")
        if isinstance(account, HttpResponse):
            return account
    ctx.update(account, platform_form=platform_form, uses_select2=True)
    return render(request, "panel/settings.html", ctx)


# ---------- one form for every managed list ----------

def _managed(request, key):
    managed = MANAGED.get(key)
    if managed is None:
        raise Http404
    return managed, context_for(request, "admin", managed.section)


@login_required
def item_form(request, key, pk=None):
    managed, ctx = _managed(request, key)
    if ctx is None:
        return wrong_role(request)
    obj = get_object_or_404(managed.model, pk=pk) if pk else None
    if obj is None and not managed.can_add:
        raise Http404
    form = managed.form(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, _("Saved."))
            return redirect(managed.back_url())
        messages.error(request, _("Please correct the highlighted fields."))
    ctx.update(managed=managed, obj=obj, form=form, back=managed.back_url(), uses_select2=True)
    return render(request, "panel/form.html", ctx)


@login_required
@require_POST
def item_delete(request, key, pk):
    managed, ctx = _managed(request, key)
    if ctx is None:
        return wrong_role(request)
    if not managed.can_delete:
        raise Http404
    obj = get_object_or_404(managed.model, pk=pk)
    try:
        obj.delete()
        messages.success(request, _("Deleted."))
    except ProtectedError:
        messages.error(request, _("This is still used by companies or machines, so it cannot be deleted. Hide it instead."))
    return redirect(managed.back_url())


# ---------- accounts ----------

def send_password_link(request, user):
    """Email a one-day link where the person chooses their own password."""
    url = request.build_absolute_uri(reverse("accounts:password_reset_confirm", kwargs={
        "uidb64": urlsafe_base64_encode(force_bytes(user.pk)), "token": default_token_generator.make_token(user)}))
    context = {"user": user, "url": url, "site_name": settings.SITE_NAME}
    subject = render_to_string("panel/email/set_password_subject.txt", context).strip()
    send_mail(subject, render_to_string("panel/email/set_password.txt", context), None, [user.email])


@workspace_view("admin", "users")
def user_new(request, ctx):
    form = UserCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        if form.cleaned_data["send_link"]:
            send_password_link(request, user)
            messages.success(request, _("Account created. We emailed %(email)s a link to set a password.") % {"email": user.email})
        else:
            messages.success(request, _("Account created. It has no password until you send a link."))
        return redirect("panel:user", pk=user.pk)
    ctx.update(form=form, uses_select2=True)
    return render(request, "panel/user_new.html", ctx)


@workspace_view("admin", "users")
def user_edit(request, ctx, pk):
    person = get_object_or_404(User, pk=pk)
    form = UserEditForm(request.POST or None, instance=User.objects.get(pk=pk), actor=request.user)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, _("Account saved."))
            return redirect("panel:user", pk=pk)
        messages.error(request, _("Please correct the highlighted fields."))
    company = Company.objects.filter(user=person).first()
    ctx.update(person=person, form=form, company=company, uses_select2=True,
               can_delete=person.pk != request.user.pk and (person.role != User.Role.ADMIN or other_admins(person).exists()))
    return render(request, "panel/user_edit.html", ctx)


@workspace_view("admin", "users")
@require_POST
def user_send_link(request, ctx, pk):
    person = get_object_or_404(User, pk=pk)
    if not person.is_active:
        messages.error(request, _("Restore the account first."))
    else:
        send_password_link(request, person)
        messages.success(request, _("We emailed %(email)s a link to set a password.") % {"email": person.email})
    return redirect("panel:user", pk=pk)


@workspace_view("admin", "users")
@require_POST
def user_delete(request, ctx, pk):
    person = get_object_or_404(User, pk=pk)
    if person.pk == request.user.pk:
        messages.error(request, _("You cannot delete your own account here."))
        return redirect("panel:user", pk=pk)
    if person.role == User.Role.ADMIN and not other_admins(person).exists():
        messages.error(request, _("This is the only active administrator."))
        return redirect("panel:user", pk=pk)
    name = person.name
    person.delete()
    messages.success(request, _("%(name)s and their company records were deleted.") % {"name": name})
    return redirect("workspace:admin", "users")


@login_required
def company_form(request, pk):
    """Add or edit the company of account pk, on the company's behalf."""
    person = get_object_or_404(User, pk=pk)
    ctx = context_for(request, "admin", "companies")
    if ctx is None:
        return wrong_role(request)
    if person.role == User.Role.ADMIN:
        raise Http404
    company = Company.objects.filter(user=person).first()
    initial = None if company else {"contact": person.name, "phone": person.phone, "email": person.email}
    # A fresh copy, so a failed save does not show half-changed values elsewhere on the page.
    instance = Company.objects.get(pk=company.pk) if company else None
    form = CompanyForm(request.POST or None, request.FILES or None, instance=instance, initial=initial, prefix="co")
    if request.method == "POST":
        if form.is_valid():
            saved = form.save(commit=False)
            if company is None:
                saved.user = person
                saved.save()
                services.created(saved, request.user, by_admin=True)
            else:
                saved.save()
                if form.has_changed():
                    services.edited_by_admin(saved, request.user)
            messages.success(request, _("Company details saved."))
            return redirect("companies:detail", pk=saved.pk)
        messages.error(request, _("Please correct the highlighted fields."))
    ctx.update(person=person, company=company, form=form, uses_select2=True)
    return render(request, "panel/company_form.html", ctx)
