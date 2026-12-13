"""Rentals: the fixed-rental request form, the request page every party shares
(fixed and partnership rentals), the agreement PDF and the workspace lists."""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET

from apps.companies.review import _badge, _datatable
from apps.machines.models import Machine
from apps.workspace.shell import workspace_view

from . import pdf, services
from .forms import ProposeForm, ReceiveForm, RentalForm, ReportForm, ReviseForm
from .models import Payment, Rental

S = Rental.Status


# ---------- the request form ----------

def rent(request, pk):
    """/machines/<pk>/rent/: the prototype's "Request a Fixed Rental"."""
    machine = get_object_or_404(Machine.objects.listed().select_related("company", "category__industry")
                                .prefetch_related("photos"), pk=pk)
    if not request.user.is_authenticated:
        return redirect(f"{reverse('accounts:login')}?next={request.path}")
    problem = services.why_not(machine, request.user)
    company = getattr(request.user, "company", None)
    initial = {}
    if company:
        initial = {"business": company.name, "contact": company.contact or request.user.name,
                   "phone": company.phone or request.user.phone, "location": company.location or company.address}
    form = RentalForm(request.POST or None, machine=machine, initial=initial)
    if request.method == "POST" and not problem:
        if form.is_valid():
            try:
                rental = services.create(machine, request.user, form.cleaned_data)
            except services.RentalError as e:
                form.add_error(None, str(e))
            else:
                services.notify(request, rental, gettext_lazy("New rental request received"), request.user)
                return redirect("rentals:sent", rental.pk)
        messages.error(request, _("Please correct the highlighted fields."))
    return render(request, "rentals/rent.html", {
        "machine": machine, "form": form, "problem": problem, "today": timezone.localdate(),
        "estimate": {"unit": machine.rate_unit, "rate": machine.rate or 0, "hours": Rental.HOURS_PER_DAY,
                     "min": machine.min_days, "max": machine.max_days}})


@login_required
def sent(request, pk):
    rental = get_object_or_404(Rental, pk=pk, renter__user=request.user)
    return render(request, "rentals/sent.html", {"rental": rental})


# ---------- the request page ----------

def _rental(request, pk):
    rental = Rental.objects.for_user(request.user).select_related(
        "machine__category__industry", "renter__user", "provider__user").filter(pk=pk).first()
    if rental is None:
        raise Http404
    return rental


def _back(request, rental):
    target = request.POST.get("next", "")
    if target.startswith(("/owner/", "/sme/", "/admin/", "/requests/")) and \
            url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(rental)


def _list_url(user, rental):
    section = "proposals" if rental.is_partnership and not user.is_platform_admin else "requests"
    return reverse("workspace:" + {"provider": "owner", "renter": "sme"}.get(user.role, "admin"), args=[section])


@login_required
def detail(request, pk):
    rental = _rental(request, pk)
    user = request.user
    is_provider, is_renter = rental.provider.user_id == user.pk, rental.renter.user_id == user.pk
    agreement = rental.agreement
    forms = {"propose": ProposeForm(initial={"start": rental.start, "end": rental.end, "total": rental.total / 100}),
             "revise": ReviseForm(terms=agreement.terms if agreement else None), "receive": ReceiveForm(),
             "report": ReportForm(model=rental.share_model)}
    extra = {"revise": {"terms": agreement.terms if agreement else None}, "report": {"model": rental.share_model}}

    if request.method == "POST":
        action = request.POST.get("action", "")
        data = request.POST
        if action in forms:
            bound = {"propose": ProposeForm, "revise": ReviseForm, "receive": ReceiveForm, "report": ReportForm}[action]
            form = bound(request.POST, **extra.get(action, {}))
            forms[action] = form
            data = dict(form.cleaned_data, payment=request.POST.get("payment")) if form.is_valid() else None
        if data is None:
            messages.error(request, _("Please correct the highlighted fields."))
        else:
            try:
                text = services.act(rental, user, action, data)
            except services.RentalError as e:
                messages.error(request, str(e))
                return _back(request, rental)
            else:
                messages.success(request, _("Updated."))
                rental.refresh_from_db()
                services.notify(request, rental, text, user)
                return _back(request, rental)

    payments = list(rental.payments.all())
    unpaid_first = any(p.due == Payment.Due.BEFORE_START and p.state != Payment.State.PAID for p in payments)
    mine_accepted = agreement and (agreement.provider_at if is_provider else agreement.renter_at)
    events = rental.events.select_related("actor")
    history = [e.status for e in events]
    proposal = getattr(rental, "partnership", None) if rental.is_partnership else None
    if proposal:
        history = [e.status for e in proposal.events.all()] + history
    report = rental.report or {}
    from apps.trust.views import rental_context  # reviews and disputes build on rentals
    return render(request, "rentals/detail.html", {
        **rental_context(rental, user),
        "proposal": proposal, "report": report,
        "report_share": report.get("share") if report.get("confirmed_at") else None,
        "rental": rental, "agreement": agreement, "terms": agreement.terms if agreement else None,
        "is_provider": is_provider, "is_renter": is_renter, "is_admin": user.is_platform_admin,
        "mine_accepted": mine_accepted, "payments": payments, "unpaid_first": unpaid_first,
        "events": events, "thread": rental.messages.select_related("sender"),
        "tracker": tracker(rental.status, history, partnership=rental.is_partnership),
        "forms": forms, "list_url": _list_url(user, rental), "methods": services.PAYMENT_METHODS,
        "demo": settings.DEMO_MODE, "my_company": getattr(user, "company", None),
        "cancellable": Rental.CANCELLABLE, "ended": Rental.ENDED,
    })


# The prototype's status tracker (ui.tsx: Tracker).
STAGE = {S.PENDING: 0, S.UNDER_REVIEW: 1, S.NEGOTIATION: 2, S.APPROVED: 3, S.PAYMENT_PENDING: 3,
         S.CONFIRMED: 3, S.ACTIVE: 3, S.COMPLETED: 4}


QUIET = ("pending", "pending_review", "under_review", "negotiation", "approved", "completed")


def tracker(status, history, *, stage=STAGE, ended=(S.REJECTED, S.CANCELLED), label=None, partnership=False):
    """[{label, state, extra}] for Submitted → Under Review → Negotiation → Approved → Completed.
    state: done, here or skipped; a rejected or cancelled rental ends with its own step.
    A partnership shows Completed only once it is completed (as the prototype)."""
    label = label or (lambda s: Rental.Status(s).label)
    labels = [_("Submitted"), _("Under Review"), _("Negotiation"), _("Approved"), _("Completed")]
    if partnership and status != S.COMPLETED:
        labels = labels[:4]
    is_ended = status in ended
    seen = {0} | {stage[h] for h in history if h in stage}
    at = max(seen) if is_ended else stage.get(status, 0)
    steps = []
    for i, name in enumerate(labels):
        past = i < at or (is_ended and i == at)
        here = not is_ended and i == at
        skipped = past and i not in seen
        done = (past and not skipped) or (here and i == len(labels) - 1)
        extra = label(status) if here and status not in QUIET else ""
        steps.append({"n": i + 1, "label": name, "done": done, "here": here, "skipped": skipped, "extra": extra})
    if is_ended:
        steps.append({"n": "", "label": label(status), "here": True, "end": True})
    return steps


@login_required
def agreement_pdf(request, pk):
    rental = _rental(request, pk)
    version = request.GET.get("v", "")
    agreement = rental.agreements.filter(version=version).first() if version.isdigit() else rental.agreement
    if agreement is None:
        raise Http404
    response = HttpResponse(pdf.agreement(rental, agreement), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="MAKRON-agreement-{rental.code}-v{agreement.version}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response


# ---------- workspace lists ----------

def _filter(rentals, f):
    if f == "open":
        return rentals.filter(status__in=Rental.OPEN)
    if f == "approved":
        return rentals.filter(status__in=Rental.LIVE)
    if f == "completed":
        return rentals.filter(status=S.COMPLETED)
    if f == "rejected":
        return rentals.filter(status__in=(S.REJECTED, S.CANCELLED))
    return rentals


def owner_requests(request, ctx):
    """/owner/requests/: the prototype's Rental Requests (owner.tsx: OwnerRequests)."""
    company = getattr(request.user, "company", None)
    rentals = Rental.objects.filter(provider=company, kind=Rental.Kind.FIXED) \
        .select_related("machine__category__industry", "renter").prefetch_related("machine__photos")
    f = request.GET.get("f") if request.GET.get("f") in ("open", "approved", "completed", "rejected") else "all"
    pills = [(key, label, _filter(rentals, key).count()) for key, label in (
        ("all", _("All")), ("open", _("Awaiting decision")), ("approved", _("Approved")),
        ("completed", _("Completed")), ("rejected", _("Rejected")))]
    ctx.update(rentals=_filter(rentals, f), f=f, pills=pills, uses_datatables=True)
    return render(request, "rentals/owner_list.html", ctx)


def active_rentals(request, ctx):
    """/owner/active/ and /sme/active/: confirmed and running rentals."""
    company = getattr(request.user, "company", None)
    rentals = Rental.objects.filter(Q(provider=company) | Q(renter=company), status__in=Rental.BLOCKING) \
        .select_related("machine", "provider", "renter").order_by("start")
    ctx.update(rentals=rentals, uses_datatables=True)
    return render(request, "rentals/active.html", ctx)


def admin_requests(request, ctx):
    """/admin/requests/: the prototype's Rental Requests table (admin.tsx)."""
    ctx.update(uses_datatables=True)
    return render(request, "rentals/admin_list.html", ctx)


@workspace_view("admin", "requests")
@require_GET
def admin_data(request, ctx):
    queryset = Rental.objects.select_related("machine", "provider", "renter")
    if request.GET.get("status") in S.values:
        queryset = queryset.filter(status=request.GET["status"])

    def row(r):
        return {
            "request": format_html('<a href="{}">{}</a>', r.get_absolute_url(), r.code),
            "machine": r.machine.name + (" · " + _("Partnership") if r.is_partnership else ""),
            "provider": r.provider.name,
            "renter": r.renter.name,
            "status": _badge(r.get_status_display(), r.badge),
        }

    return _datatable(request, queryset,
                      {"request": "id", "machine": "machine__name", "provider": "provider__name",
                       "renter": "renter__name", "status": "status"},
                      ["machine__name", "provider__name", "renter__name", "business", "location"], row)
