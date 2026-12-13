"""Dashboards and analytics: the provider's Asset Utilization and Analytics,
the overview dashboards, the administrator's Platform Analytics and the public
SDG 9 Impact page (makron/web/src/owner.tsx, sme.tsx, dash.tsx, admin.tsx, public.tsx)."""
from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.companies.views import company_of
from apps.finance.forms import PeriodForm
from apps.machines.models import Machine, SavedMachine
from apps.partnerships.models import Proposal
from apps.rentals.models import Rental

from . import stats
from .forms import TermsForm


def _short(name):
    """The machine name without its bracketed detail, as the prototype's stats."""
    return name.split(" (")[0]


# ---------- Asset Utilization ----------

def utilization_section(request, ctx):
    """/owner/utilization/: the prototype's Asset Utilization (owner.tsx: Utilization)."""
    company = company_of(request.user)
    failed = None
    if request.method == "POST":
        machine = get_object_or_404(Machine, pk=request.POST.get("machine") or 0, company=company, is_removed=False)
        form = TermsForm(request.POST, instance=machine, prefix=f"m{machine.pk}")
        if form.is_valid():
            machine = form.save()
            machine.terms_updated_at = timezone.now()
            machine.save(update_fields=["availability", "rate", "min_days", "partner_on", "share_pct", "share_model",
                                        "terms_updated_at", "updated_at"])
            messages.success(request, _("Terms updated. The marketplace and dashboard use the new terms"))
            return redirect("workspace:owner", "utilization")
        messages.error(request, _("Please correct the highlighted fields."))
        failed = form

    rows = stats.utilization(company)
    for row in rows:
        m = row["machine"]
        row["form"] = failed if failed is not None and failed.instance.pk == m.pk else TermsForm(instance=m, prefix=f"m{m.pk}")
    ctx.update(rows=rows, failed=failed.instance.pk if failed is not None else None, uses_charts=True,
               uses_datatables=True)
    if rows:
        ranked = sorted(rows, key=lambda r: -r["util"])
        ctx.update(average=stats.rounded(sum(r["util"] for r in rows), len(rows), scale=1),
                   highest=ranked[0], highest_name=_short(ranked[0]["machine"].name),
                   idlest=ranked[-1], idlest_name=_short(ranked[-1]["machine"].name),
                   high=[r for r in rows if r["util"] >= 60], idle=[r for r in rows if r["util"] <= 40])
    return render(request, "analytics/utilization.html", ctx)


# ---------- Analytics ----------

def analytics_section(request, ctx):
    """/owner/analytics/: the prototype's Analytics (dash.tsx: Analytics)."""
    form = PeriodForm(request.GET or None)
    period = form if form.is_bound and form.is_valid() else PeriodForm({})
    period.is_valid()  # with no dates it is always the last 90 days
    start, end = period.cleaned_data["start"], period.cleaned_data["end"]
    if not form.is_bound:
        form = PeriodForm(initial={"start": start, "end": end})
    ctx.update(form=form, data=stats.analytics(company_of(request.user), start, end))
    return render(request, "analytics/owner.html", ctx)


# ---------- overviews ----------

def provider_dashboard(company):
    """The prototype's owner overview: numbers, portfolio, charts and activity."""
    machines = Machine.objects.filter(company=company, is_removed=False).select_related(
        "category__industry").prefetch_related("photos").order_by("pk")
    fixed = Rental.objects.filter(provider=company, kind=Rental.Kind.FIXED)
    util = stats.utilization(company)
    return {
        "listed": machines.count(),
        "available": machines.listed().exclude(availability=Machine.Availability.UNAVAILABLE).count(),
        "revenue": fixed.filter(status__in=(*Rental.LIVE, Rental.Status.COMPLETED)).aggregate(
            total=Sum("total"))["total"] or 0,
        "portfolio": list(machines),
        "columns": stats.columns(stats.stage_groups(fixed, Proposal.objects.filter(provider=company))),
        "util": util[:6],
    }


def renter_dashboard(user, company):
    """The prototype's renter overview: saved machines, charts and partnerships."""
    proposals = Proposal.objects.filter(renter=company)
    saved = SavedMachine.objects.filter(user=user, machine__in=Machine.objects.listed()).select_related(
        "machine__category__industry", "machine__company").prefetch_related("machine__photos")
    return {
        "saved": [s.machine for s in saved[:4]],
        "columns": stats.columns(stats.stage_groups(Rental.objects.filter(renter=company, kind=Rental.Kind.FIXED),
                                                    proposals)),
        "partnerships": {"active": proposals.filter(status=Proposal.Status.APPROVED).count(),
                         "pending": proposals.filter(status__in=Proposal.OPEN).count(),
                         "completed": proposals.filter(status=Proposal.Status.COMPLETED).count(),
                         "recent": list(proposals.order_by("-created_at")[:4])},
    }


# ---------- platform statistics ----------

def admin_analytics(request, ctx):
    """/admin/analytics/: the prototype's Platform Analytics (admin.tsx: ImpactStats)."""
    ctx.update(impact=stats.impact())
    return render(request, "analytics/admin.html", ctx)


def impact_page(request):
    """/impact/: the prototype's SDG 9 Impact Dashboard (public.tsx)."""
    return render(request, "analytics/impact.html", {"impact": stats.impact()})
