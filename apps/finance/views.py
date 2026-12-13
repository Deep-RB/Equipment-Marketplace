"""Payments, receipts, agreements, earnings and machine depreciation: the
prototype's More tools pages (makron/web/src/dash.tsx: Payments, Agreements,
Analytics earnings, Depreciation; admin.tsx: agreements, payments)."""
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import OuterRef, Q, Subquery, Sum
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.timezone import localtime
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.companies.review import _badge, _datatable
from apps.companies.views import company_of
from apps.core.templatetags.makron import money, num
from apps.machines.views import own_machines
from apps.rentals import pdf
from apps.rentals.forms import ReceiveForm
from apps.rentals.models import Agreement, Payment, Rental
from apps.rentals.services import PAYMENT_METHODS
from apps.workspace.shell import workspace_view

from . import assets
from .forms import AssetForm, PeriodForm, SuggestForm

P = Payment.State


def _mine(user):
    company = company_of(user)
    return Q(rental__provider=company) | Q(rental__renter=company)


# ---------- payments ----------

def payments_section(request, ctx):
    """/owner/payments/ and /sme/payments/: every payment of the company's rentals."""
    payments = Payment.objects.filter(_mine(request.user)).select_related("rental__machine", "rental__provider") \
        .order_by("-pk")
    totals = {row["state"]: row["total"] for row in payments.order_by().values("state").annotate(total=Sum("amount"))}
    ctx.update(payments=payments, paid=totals.get(P.PAID, 0), due=totals.get(P.DUE, 0),
               scheduled=totals.get(P.SCHEDULED, 0), methods=PAYMENT_METHODS, receive=ReceiveForm(),
               is_provider=request.user.is_provider, uses_datatables=True)
    return render(request, "finance/payments.html", ctx)


@login_required
def receipt(request, pk):
    payment = get_object_or_404(
        Payment.objects.select_related("rental__machine", "rental__provider", "rental__renter"),
        pk=pk, state=P.PAID, rental__in=Rental.objects.for_user(request.user))
    response = HttpResponse(pdf.receipt(payment), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="MAKRON-receipt-{payment.code}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response


# ---------- agreements ----------

def latest_agreements(rentals):
    newest = Agreement.objects.filter(rental=OuterRef("rental")).order_by("-version").values("pk")[:1]
    return Agreement.objects.filter(rental__in=rentals, pk=Subquery(newest)) \
        .select_related("rental__machine").order_by("-rental_id")


def agreements_section(request, ctx):
    """/owner/agreements/ and /sme/agreements/: the latest agreement of each rental."""
    company = company_of(request.user)
    rentals = Rental.objects.filter(Q(provider=company) | Q(renter=company))
    ctx.update(agreements=latest_agreements(rentals), uses_datatables=True)
    return render(request, "finance/agreements.html", ctx)


def _when(moment):
    return num(date_format(localtime(moment), "j M Y")) if moment else "—"


def admin_agreements(request, ctx):
    ctx.update(uses_datatables=True)
    return render(request, "finance/admin_agreements.html", ctx)


@workspace_view("admin", "agreements")
@require_GET
def admin_agreements_data(request, ctx):
    queryset = Agreement.objects.select_related("rental__machine")

    def row(a):
        pdf_url = reverse("rentals:pdf", args=[a.rental_id]) + "?" + urlencode({"v": a.version})
        return {
            "request": format_html('<a href="{}">{}</a>', a.rental.get_absolute_url(), a.rental.code),
            "machine": a.rental.machine.name,
            "version": num(a.version),
            "provider_at": _when(a.provider_at),
            "renter_at": _when(a.renter_at),
            "pdf": format_html('<a class="btn ghost sm" href="{}">PDF</a>', pdf_url),
        }

    return _datatable(request, queryset,
                      {"request": "rental_id", "machine": "rental__machine__name", "version": "version",
                       "provider_at": "provider_at", "renter_at": "renter_at"},
                      ["rental__machine__name", "rental__provider__name", "rental__renter__name"], row)


def admin_payments(request, ctx):
    ctx.update(uses_datatables=True)
    return render(request, "finance/admin_payments.html", ctx)


@workspace_view("admin", "payments")
@require_GET
def admin_payments_data(request, ctx):
    queryset = Payment.objects.select_related("rental__machine")
    if request.GET.get("state") in P.values:
        queryset = queryset.filter(state=request.GET["state"])

    def row(p):
        receipt_link = format_html('<a class="btn ghost sm" href="{}">{}</a>', reverse("finance:receipt", args=[p.pk]),
                                   _("Download receipt")) if p.state == P.PAID else "—"
        return {
            "request": format_html('<a href="{}">{}</a>', p.rental.get_absolute_url(), p.rental.code),
            "machine": p.rental.machine.name,
            "kind": p.get_kind_display(),
            "amount": money(p.amount),
            "state": _badge(p.get_state_display(), p.badge),
            "reference": p.reference or "—",
            "receipt": receipt_link,
        }

    return _datatable(request, queryset,
                      {"request": "rental_id", "machine": "rental__machine__name", "kind": "kind", "amount": "amount",
                       "state": "state", "reference": "reference"},
                      ["rental__machine__name", "rental__provider__name", "rental__renter__name", "reference"], row)


# ---------- earnings ----------

def earnings_section(request, ctx):
    """/owner/earnings/: the prototype's Earnings (dash.tsx: Analytics earnings)."""
    form = PeriodForm(request.GET or None)
    period = form if form.is_bound and form.is_valid() else PeriodForm({})
    period.is_valid()  # with no dates it is always the last 90 days
    start, end = period.cleaned_data["start"], period.cleaned_data["end"]
    if not form.is_bound:
        form = PeriodForm(initial={"start": start, "end": end})
    ctx.update(form=form, data=assets.earnings(company_of(request.user), start, end))
    return render(request, "finance/earnings.html", ctx)


# ---------- machine depreciation ----------

def depreciation_section(request, ctx):
    """/owner/depreciation/: the prototype's Machine Depreciation (dash.tsx)."""
    machines = list(own_machines(request.user).order_by("name"))
    ctx.update(machines=machines)
    if not machines:
        return render(request, "finance/depreciation.html", ctx)
    wanted = request.POST.get("machine") or request.GET.get("machine")
    machine = next((m for m in machines if str(m.pk) == wanted), None)
    if machine is None:
        if request.method == "POST":
            raise Http404
        machine = next((m for m in machines if m.price and m.purchase_date), machines[0])
    here = reverse("workspace:owner", args=["depreciation"]) + "?" + urlencode({"machine": machine.pk})

    form = AssetForm(request.POST if request.method == "POST" else None, instance=machine)
    if request.method == "POST":
        if form.is_valid():
            form.save(commit=False)
            machine.save(update_fields=["price", "purchase_date", "life_years", "salvage", "condition", "updated_at"])
            messages.success(request, _("Saved."))
            return redirect(here)
        messages.error(request, _("Please correct the highlighted fields."))

    asset = assets.asset(machine)
    suggestion = None
    if asset:
        start = {"annual_dep": asset["annual"] if asset["remaining_months"] else 0,
                 "annual_maint": asset["maintenance_year"], "rental_days": 150, "power_day": 0, "operator_day": 0,
                 "margin": 20}
        suggest = SuggestForm(request.GET if "rental_days" in request.GET else None, initial=start)
        if suggest.is_bound and suggest.is_valid():
            suggestion = assets.suggest(**suggest.cleaned_data)
    else:
        suggest = None
    ctx.update(machine=machine, asset=asset, form=form, suggest=suggest, suggestion=suggestion,
               asset_open=asset is None or form.errors, uses_select2=True)
    return render(request, "finance/depreciation.html", ctx)
