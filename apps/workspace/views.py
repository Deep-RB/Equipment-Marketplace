from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render

from apps.accounts.sms import sms_enabled
from apps.accounts.views import settings_section
from apps.companies import review
from apps.companies.views import company_of, profile_section
from apps.machines import market, views as machines
from apps.rentals import services as rental_services
from apps.rentals import views as rentals
from apps.partnerships import views as partnerships
from apps.finance import views as finance
from apps.analytics import stats as analytics_stats, views as analytics
from apps.notifications.views import notifications_section
from apps.assistant.views import admin_chat
from apps.trust import views as trust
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
    else:
        ctx["company"] = company_of(user)
        ctx["rental_stats"] = rental_services.overview(ctx["company"], user.is_provider)
        ctx["partner_stats"] = partnerships.overview(ctx["company"], user.is_provider)
        ctx["activity"] = analytics_stats.activity(user)
        ctx["uses_charts"] = True
        if user.is_provider:
            ctx["machine_stats"] = machines.provider_stats(ctx["company"])
            ctx["dash"] = analytics.provider_dashboard(ctx["company"])
        else:
            ctx["dash"] = analytics.renter_dashboard(user, ctx["company"])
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
    ("admin", "settings"): panel.settings_section,
    ("owner", "company-profile"): profile_section,
    ("sme", "profile"): profile_section,
    ("admin", "providers"): review.provider_queue,
    ("admin", "renters"): review.renter_queue,
    ("admin", "companies"): review.all_companies,
    ("admin", "users"): review.users_section,
    ("admin", "categories"): panel.catalog_section,
    ("admin", "machines"): machine_review.machines_section,
    ("owner", "requests"): rentals.owner_requests,
    ("owner", "active"): rentals.active_rentals,
    ("sme", "requests"): partnerships.my_requests,
    ("owner", "proposals"): partnerships.owner_proposals,
    ("sme", "proposals"): partnerships.sme_proposals,
    ("sme", "active"): rentals.active_rentals,
    ("admin", "requests"): rentals.admin_requests,
    ("owner", "equipment"): machines.my_equipment,
    ("owner", "add-equipment"): machines.add_equipment,
    ("owner", "maintenance"): machines.maintenance_section,
    ("sme", "explore"): market.explore_section,
    ("sme", "saved"): market.saved_section,
    ("admin", "content"): panel.content_section,
    ("owner", "payments"): finance.payments_section,
    ("sme", "payments"): finance.payments_section,
    ("owner", "agreements"): finance.agreements_section,
    ("sme", "agreements"): finance.agreements_section,
    ("admin", "agreements"): finance.admin_agreements,
    ("admin", "payments"): finance.admin_payments,
    ("owner", "earnings"): finance.earnings_section,
    ("owner", "depreciation"): finance.depreciation_section,
    ("owner", "utilization"): analytics.utilization_section,
    ("owner", "analytics"): analytics.analytics_section,
    ("admin", "analytics"): analytics.admin_analytics,
    ("owner", "notifications"): notifications_section,
    ("sme", "notifications"): notifications_section,
    ("admin", "notifications"): notifications_section,
    ("owner", "reviews"): trust.reviews_section,
    ("sme", "reviews"): trust.reviews_section,
    ("admin", "reviews"): trust.admin_reviews,
    ("admin", "disputes"): trust.admin_disputes,
    ("admin", "chat"): admin_chat,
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
