"""Production partnerships (Phase 6): the proposal form, the proposal page
both companies share, and the workspace lists."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.machines.models import Machine
from apps.rentals.models import Rental
from apps.rentals.views import tracker

from . import services
from .forms import ProposalForm, ReviseForm
from .models import Proposal

S = Proposal.Status
STAGE = {S.PENDING_REVIEW: 0, S.UNDER_REVIEW: 1, S.NEGOTIATION: 2, S.APPROVED: 3, S.COMPLETED: 4}


# ---------- the proposal form ----------

def propose(request, pk):
    """/machines/<pk>/propose/: the prototype's "Propose a Production Partnership"."""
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
    form = ProposalForm(request.POST or None, machine=machine, initial=initial)
    if request.method == "POST" and not problem:
        if form.is_valid():
            try:
                proposal = services.create(machine, request.user, form.cleaned_data)
            except services.PartnershipError as e:
                form.add_error(None, str(e))
            else:
                services.notify(request, proposal, gettext_lazy("New partnership proposal received"), request.user)
                return redirect("partnerships:sent", proposal.pk)
        messages.error(request, _("Please correct the highlighted fields."))
    locked = len(services.allowed_models(machine)) == 1
    return render(request, "partnerships/propose.html", {
        "machine": machine, "form": form, "problem": problem, "locked": locked, "today": timezone.localdate()})


@login_required
def sent(request, pk):
    proposal = get_object_or_404(Proposal, pk=pk, renter__user=request.user)
    return render(request, "partnerships/sent.html", {"proposal": proposal})


# ---------- the proposal page ----------

def _list_url(user):
    return reverse("workspace:" + {"provider": "owner", "renter": "sme"}.get(user.role, "admin"),
                   args=["proposals" if not user.is_platform_admin else "requests"])


def _back(request, proposal):
    target = request.POST.get("next", "")
    if target.startswith(("/owner/", "/sme/", "/proposals/")) and \
            url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(proposal)


def proposal_tracker(status, history):
    return tracker(status, history, stage=STAGE, ended=Proposal.CLOSED, partnership=True,
                   label=lambda s: Proposal.Status(s).label)


@login_required
def detail(request, pk):
    proposal = Proposal.objects.for_user(request.user).select_related(
        "machine__category__industry", "renter__user", "provider__user", "rental").filter(pk=pk).first()
    if proposal is None:
        raise Http404
    user = request.user
    revise = ReviseForm(proposal=proposal)
    if request.method == "POST":
        action = request.POST.get("action", "")
        data = request.POST
        if action == "revise":
            revise = ReviseForm(request.POST, proposal=proposal)
            data = revise.cleaned_data if revise.is_valid() else None
        if data is None:
            messages.error(request, _("Please correct the highlighted fields."))
        else:
            try:
                text = services.act(proposal, user, action, data)
            except services.PartnershipError as e:
                messages.error(request, str(e))
                return _back(request, proposal)
            messages.success(request, _("Updated."))
            proposal.refresh_from_db()
            services.notify(request, proposal, text, user)
            return _back(request, proposal)
    events = proposal.events.select_related("actor")
    return render(request, "partnerships/detail.html", {
        "proposal": proposal, "events": events, "revise": revise, "list_url": _list_url(user),
        "is_provider": proposal.provider.user_id == user.pk, "is_renter": proposal.renter.user_id == user.pk,
        "is_admin": user.is_platform_admin, "open": Proposal.OPEN,
        "tracker": proposal_tracker(proposal.status, [e.status for e in events]),
    })


# ---------- workspace lists ----------

def _proposals(**filters):
    return Proposal.objects.filter(**filters).select_related("machine__category__industry", "renter", "provider") \
        .prefetch_related("machine__photos")


def _filter(proposals, f):
    if f == "open":
        return proposals.filter(status__in=Proposal.OPEN)
    if f == "closed":
        return proposals.filter(status__in=Proposal.CLOSED)
    if f in (S.APPROVED, S.COMPLETED):
        return proposals.filter(status=f)
    return proposals


def owner_proposals(request, ctx):
    """/owner/proposals/: the prototype's Partnership Proposals (owner.tsx: OwnerProposals)."""
    proposals = _proposals(provider=getattr(request.user, "company", None))
    f = request.GET.get("f") if request.GET.get("f") in ("open", "approved", "completed", "closed") else "all"
    pills = [(key, label, _filter(proposals, key).count()) for key, label in (
        ("all", _("All")), ("open", _("Awaiting decision")), ("approved", _("Approved")),
        ("completed", _("Completed")), ("closed", _("Rejected / withdrawn")))]
    estimate = sum(p.owner_share for p in proposals.filter(status__in=(*Proposal.OPEN, S.APPROVED)))
    ctx.update(proposals=_filter(proposals, f), f=f, pills=pills, uses_datatables=True, estimate=estimate,
               counts={"open": pills[1][2], "approved": pills[2][2], "completed": pills[3][2]})
    return render(request, "partnerships/owner_list.html", ctx)


def sme_proposals(request, ctx):
    """/sme/proposals/: the prototype's Partnership Proposals for the renter (sme.tsx: SmeProposals)."""
    proposals = _proposals(renter=getattr(request.user, "company", None))
    counts = {"review": proposals.filter(status__in=(S.PENDING_REVIEW, S.UNDER_REVIEW)).count(),
              "negotiation": proposals.filter(status=S.NEGOTIATION).count(),
              "approved": proposals.filter(status=S.APPROVED).count(),
              "completed": proposals.filter(status=S.COMPLETED).count()}
    ctx.update(proposals=proposals, counts=counts, uses_datatables=True)
    return render(request, "partnerships/sme_list.html", ctx)


def entries(company):
    """Fixed rental requests and partnership proposals as one list for the renter,
    newest first (sme.tsx: entries). A proposal stands for its partnership, so the
    rental its acceptance made is not listed twice."""
    rentals = Rental.objects.filter(renter=company, kind=Rental.Kind.FIXED) \
        .select_related("machine__category__industry", "provider").prefetch_related("machine__photos")
    out = [{"code": r.code, "url": r.get_absolute_url(), "machine": r.machine, "kind": "fixed", "at": r.created_at,
            "amount": r.total, "status": r.status, "status_label": r.get_status_display(), "badge": r.badge,
            "other": r.provider.name} for r in rentals]
    out += [{"code": p.code, "url": p.get_absolute_url(), "machine": p.machine, "kind": "partner",
             "at": p.created_at, "amount": p.owner_share, "status": p.status, "status_label": p.get_status_display(),
             "badge": p.badge, "project": p.project, "other": p.provider.name}
            for p in _proposals(renter=company)]
    return sorted(out, key=lambda e: e["at"], reverse=True)


def my_requests(request, ctx):
    """/sme/requests/: the prototype's My Requests (sme.tsx: MyRequests)."""
    rows = entries(getattr(request.user, "company", None))
    tab = request.GET.get("tab") if request.GET.get("tab") in ("fixed", "partner") else "all"
    labels = {}
    for e in rows:
        labels.setdefault(e["status"], e["status_label"])
    known = {*Rental.Status.values, *Proposal.Status.values}
    status = request.GET.get("status") if request.GET.get("status") in known else ""
    shown = [e for e in rows if (tab == "all" or e["kind"] == tab) and (not status or e["status"] == status)]
    ctx.update(entries=shown, tab=tab, statuses=list(labels.items()), status=status, uses_datatables=True,
               tabs=[("all", _("All"), len(rows)),
                     ("fixed", _("Fixed Rental"), sum(e["kind"] == "fixed" for e in rows)),
                     ("partner", _("Partnerships"), sum(e["kind"] == "partner" for e in rows))])
    return render(request, "rentals/renter_list.html", ctx)


def overview(company, provider):
    """Proposal numbers for the overviews; the renter's also merge requests and proposals."""
    stats = services.overview(company, provider)
    if not provider:
        rows = entries(company)
        stats["entries"] = rows[:5]
        stats["requests"] = {
            "total": len(rows),
            "open": sum(e["status"] in (*Rental.OPEN, *Proposal.OPEN) for e in rows),
            "approved": sum(e["status"] in (*Rental.LIVE,) for e in rows),
        }
    return stats

