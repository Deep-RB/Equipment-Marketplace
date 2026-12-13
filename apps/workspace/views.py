from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render

from apps.accounts.models import User
from apps.accounts.sms import sms_enabled
from apps.accounts.views import settings_section
from apps.companies import review
from apps.companies.views import company_of, profile_section
from apps.machines import market, views as machines
from apps.machines.models import Machine
from apps.machines import review as machine_review
from apps.panel import views as panel

from .shell import context_for, wrong_role


@login_required
def home(request):
    """/dashboard/ sends each person to their own workspace."""
    return redirect(request.user.home_url)


@login_required
def space_root(request, space):
    return redirect("workspace:" + space, "overview")


def overview(request, ctx):
    user = request.user
    ctx["sms_enabled"] = sms_enabled()
    if user.is_platform_admin:
        ctx.update(review.overview_data())
        ctx["machine_stats"] = machine_review.admin_stats()
        ctx["recent_users"] = User.objects.exclude(role=User.Role.ADMIN).select_related("company") \
            .order_by("-date_joined")[:8]
    else:
        ctx["company"] = company_of(user)
        if user.is_provider:
            ctx["machine_stats"] = machines.provider_stats(ctx["company"])
        else:
            ctx["saved_count"] = user.saved_machines.filter(machine__in=Machine.objects.listed()).count()
            ctx["suggested"] = market.suggested(ctx["company"])
    return render(request, "workspace/overview.html", ctx)


def account_settings(request, ctx):
    result = settings_section(request, ctx["space"])
    if isinstance(result, HttpResponse):
        return result
    ctx.update(result)
    return render(request, "workspace/settings.html", ctx)


# Built sections. Any other section in the menus shows "coming in Phase N".
HANDLERS = {
    ("owner", "overview"): overview,
    ("sme", "overview"): overview,
    ("admin", "overview"): overview,
    ("owner", "settings"): account_settings,
    ("sme", "settings"): account_settings,
    ("admin", "settings"): account_settings,
    ("owner", "company-profile"): profile_section,
    ("sme", "profile"): profile_section,
    ("admin", "providers"): review.provider_queue,
    ("admin", "renters"): review.renter_queue,
    ("admin", "companies"): review.all_companies,
    ("admin", "users"): review.users_section,
    ("admin", "categories"): panel.catalog_section,
    ("admin", "machines"): machine_review.machines_section,
    ("owner", "equipment"): machines.my_equipment,
    ("owner", "add-equipment"): machines.add_equipment,
    ("owner", "maintenance"): machines.maintenance_section,
    ("sme", "explore"): market.explore_section,
    ("sme", "saved"): market.saved_section,
    ("admin", "content"): panel.content_section,
    ("admin", "platform"): panel.platform_section,
}


@login_required
def section(request, space, section):
    ctx = context_for(request, space, section)
    if ctx is None:
        return wrong_role(request)
    if ctx["item"] is None:
        raise Http404
    handler = HANDLERS.get((space, section))
    if handler is None:
        return render(request, "workspace/coming.html", ctx)
    return handler(request, ctx)
