"""Utilization, analytics, platform statistics, stage counts and the activity
feed, worked out as the prototype does (makron/web/src/demo/server.ts:
dayset, utilization, analytics, impact, overview, activity)."""
from collections import Counter
from datetime import timedelta

from django.db.models import Count, OuterRef, Q, Subquery, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_noop as N_

from apps.accounts.models import User
from apps.companies.models import Company
from apps.companies.models import Event as CompanyEvent
from apps.finance.assets import earnings
from apps.machines.models import Block, Machine
from apps.partnerships.models import Proposal, ProposalEvent
from apps.rentals.models import Event, Rental
from apps.rentals.services import busy

S, P = Rental.Status, Proposal.Status
BOOKED = (S.CONFIRMED, S.ACTIVE, S.COMPLETED)   # rentals that used (or will use) the machine's days
SPAN = 90                                         # utilization looks at the last 90 days
HOURS_A_DAY = 8


def rounded(numerator, denominator, tenths=False, scale=None):
    """JavaScript's Math.round of numerator / denominator as a percentage (half
    up): an int, or in tenths (125 for 12.5%) when tenths is set. scale=1 rounds
    the plain quotient."""
    if denominator <= 0:
        return 0
    scale = scale or (1000 if tenths else 100)
    return (2 * scale * numerator + denominator) // (2 * denominator)


def tenths(value):
    """125 -> "12.5", 120 -> "12"."""
    whole, rest = divmod(value, 10)
    return f"{whole}.{rest}" if rest else str(whole)


def dayset(rows, start, end):
    """(machine_id, day) for every day from start to end that rows (anything with
    machine_id, start and end) cover."""
    days = set()
    for machine_id, first, last in rows.values_list("machine_id", "start", "end"):
        day, stop = max(first, start), min(last, end)
        while day <= stop:
            days.add((machine_id, day))
            day += timedelta(days=1)
    return days


def _per_machine(days):
    return Counter(machine_id for machine_id, _day in days)


def utilization(company):
    """Each machine's share of the last 90 days that was booked (the prototype's
    /api/utilization, without its illustrative override)."""
    today = timezone.localdate()
    machines = list(Machine.objects.filter(company=company, is_removed=False)
                    .select_related("category__industry").prefetch_related("photos").order_by("pk"))
    booked = _per_machine(dayset(Rental.objects.filter(machine__in=machines, status__in=BOOKED),
                                 today - timedelta(days=SPAN - 1), today))
    rows = []
    for m in machines:
        util = rounded(booked[m.pk], SPAN)
        rows.append({"machine": m, "util": util, "idle": 100 - util, "days": booked[m.pk]})
    return rows


def analytics(company, start, end):
    """The prototype's Analytics page: earnings plus booked and idle time."""
    data = earnings(company, start, end)
    machines = list(Machine.objects.filter(company=company, is_removed=False).order_by("pk"))
    booked = dayset(Rental.objects.filter(machine__in=machines, status__in=BOOKED), start, end)
    blocked = dayset(Block.objects.filter(machine__in=machines), start, end) - booked
    span = (end - start).days + 1
    available_days = span * len(machines) - len(blocked)
    today = timezone.localdate()
    listed = set(Machine.objects.filter(pk__in=[m.pk for m in machines]).listed().values_list("pk", flat=True))
    by_booked, by_blocked = _per_machine(booked), _per_machine(blocked)
    data.update(
        machines=len(machines),
        rented=Rental.objects.filter(machine__in=machines, status=S.ACTIVE).values("machine").distinct().count(),
        available=sum(1 for m in machines if m.pk in listed and m.availability != Machine.Availability.UNAVAILABLE
                      and not busy(m, today, today)),
        booked_hours=len(booked) * HOURS_A_DAY,
        idle_hours=(available_days - len(booked)) * HOURS_A_DAY,
        utilization=tenths(rounded(len(booked), available_days, tenths=True)),
        per_machine=[{"machine": m, "value": rounded(by_booked[m.pk], max(span - by_blocked[m.pk], 1), tenths=True)}
                     for m in machines],
    )
    top = max((row["value"] for row in data["per_machine"]), default=0) or 1
    for row in data["per_machine"]:
        row["label"], row["width"] = tenths(row["value"]), round(100 * row["value"] / top, 1)
    return data


def impact():
    """Platform statistics (the prototype's impact(): home page, SDG 9 page, admin)."""
    today = timezone.localdate()
    done = Rental.objects.filter(status=S.COMPLETED)
    machines = Machine.objects.filter(status=Machine.Status.APPROVED, is_removed=False).count()
    booked = dayset(Rental.objects.filter(status__in=BOOKED), today - timedelta(days=SPAN - 1), today)
    days = sum((r.end - r.start).days + 1 for r in done.only("start", "end"))
    return {
        "factories": Company.objects.filter(user__role=User.Role.PROVIDER).count(),
        "verified": Company.objects.filter(status=Company.Status.VERIFIED).count(),
        "machines": machines,
        "completed": done.count(),
        "businesses": done.values("renter").distinct().count(),
        "hours": days * HOURS_A_DAY,
        "value": done.aggregate(total=Sum("total"))["total"] or 0,
        "utilized": tenths(rounded(len(booked), machines * SPAN, tenths=True)),
    }


# ---------- overview charts ----------

STAGES = [
    (N_("Awaiting review"), (S.PENDING, S.UNDER_REVIEW), (P.PENDING_REVIEW, P.UNDER_REVIEW)),
    (N_("Negotiation"), (S.NEGOTIATION,), (P.NEGOTIATION,)),
    (N_("Approved / in progress"), Rental.LIVE, (P.APPROVED,)),
    (N_("Completed"), (S.COMPLETED,), (P.COMPLETED,)),
    (N_("Rejected / withdrawn"), (S.REJECTED, S.CANCELLED), (P.REJECTED, P.WITHDRAWN, P.CANCELLED)),
]


def stage_groups(rentals, proposals):
    """Fixed rentals and proposals counted by stage, for the grouped column chart."""
    r = dict(rentals.order_by().values_list("status").annotate(n=Count("pk")))
    p = dict(proposals.order_by().values_list("status").annotate(n=Count("pk")))
    return [{"label": label, "values": [sum(r.get(s, 0) for s in rs), sum(p.get(s, 0) for s in ps)]}
            for label, rs, ps in STAGES]


def columns(groups):
    """Scale for the grouped column chart, as the prototype's GroupedColumns."""
    top_value = max([1, *(v for g in groups for v in g["values"])])
    step = max(1, -(-top_value // 4))
    top = step * (top_value // step + 1)
    for g in groups:
        g["bars"] = [{"value": v, "height": round(100 * v / top, 2)} for v in g["values"]]
    return {"groups": groups, "ticks": [{"value": v, "bottom": round(100 * v / top, 2)} for v in range(0, top + 1, step)]}


# ---------- the activity feed ----------

RENTAL_TEXT = {
    S.PENDING: N_("New rental request submitted"), S.UNDER_REVIEW: N_("Rental request under review"),
    S.NEGOTIATION: N_("Rental request moved to negotiation"), S.APPROVED: N_("Rental request approved"),
    S.PAYMENT_PENDING: N_("Agreement accepted; payment due"), S.CONFIRMED: N_("Rental confirmed"),
    S.ACTIVE: N_("Rental started"), S.COMPLETED: N_("Rental completed"), S.REJECTED: N_("Rental request rejected"),
    S.CANCELLED: N_("Rental cancelled"),
}
PROPOSAL_TEXT = {
    P.PENDING_REVIEW: N_("Partnership proposal received"), P.UNDER_REVIEW: N_("Partnership proposal under review"),
    P.NEGOTIATION: N_("Partnership proposal moved to negotiation"), P.APPROVED: N_("Partnership proposal approved"),
    P.REJECTED: N_("Partnership proposal rejected"), P.WITHDRAWN: N_("Partnership proposal withdrawn"),
    P.COMPLETED: N_("Partnership completed"), P.CANCELLED: N_("Partnership cancelled"),
}


def activity(user, limit=8):
    """The newest happenings for one person: rental and proposal steps, new or
    changed listings (providers) and the company's verification steps."""
    company = getattr(user, "company", None)
    if not company:
        return []
    mine = Q(provider=company) | Q(renter=company)
    items = []
    for e in Event.objects.filter(rental__in=Rental.objects.filter(mine)).select_related(
            "rental__machine", "rental__renter").order_by("-at", "-pk")[:limit]:
        r = e.rental
        title = N_("Partnership agreement prepared") if r.is_partnership and e.status == S.APPROVED \
            else RENTAL_TEXT.get(e.status, e.status)
        items.append({"at": e.at, "kind": "request", "title": title, "url": r.get_absolute_url(),
                      "detail": f"{r.code} · {r.machine.name} · {r.renter.name}"})
    first = ProposalEvent.objects.filter(proposal=OuterRef("proposal")).order_by("at", "pk").values("pk")[:1]
    for e in ProposalEvent.objects.filter(proposal__in=Proposal.objects.filter(mine)).annotate(
            first=Subquery(first)).select_related("proposal__renter").order_by("-at", "-pk")[:limit]:
        p = e.proposal
        title = PROPOSAL_TEXT.get(e.status, e.status)
        if e.status == P.PENDING_REVIEW and p.renter_id == company.pk:
            title = N_("Partnership proposal submitted") if e.pk == e.first else N_("Partnership proposal revised")
        items.append({"at": e.at, "kind": "proposal", "title": title, "url": p.get_absolute_url(),
                      "detail": f"{p.code} · {p.project} · {p.renter.name}"})
    if user.is_provider:
        for m in Machine.objects.filter(company=company, is_removed=False).order_by("-created_at")[:limit]:
            items.append({"at": m.created_at, "kind": "machine", "title": N_("New machine listed"),
                          "url": m.get_absolute_url(), "detail": m.name})
        for m in Machine.objects.filter(company=company, is_removed=False, terms_updated_at__isnull=False) \
                .order_by("-terms_updated_at")[:limit]:
            items.append({"at": m.terms_updated_at, "kind": "machine", "title": N_("Rental terms adjusted"),
                          "url": m.get_absolute_url(), "detail": m.name})
    profile = reverse("workspace:owner", args=["company-profile"]) if user.is_provider \
        else reverse("workspace:sme", args=["profile"])
    for e in CompanyEvent.objects.filter(company=company).order_by("-at", "-pk")[:limit]:
        items.append({"at": e.at, "kind": "verification", "title": N_("Verification status changed"),
                      "url": profile, "detail": e.get_status_display()})
    items.sort(key=lambda item: item["at"], reverse=True)
    return items[:limit]
