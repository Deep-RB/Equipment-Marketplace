"""The rental workflow, as in the prototype (demo/server.ts: action()).

Fixed rental: Pending → Under Review → Negotiation → Approved → Payment Pending
→ Confirmed → Active → Completed; Rejected or Cancelled on the way.
Partnership rental (made from an accepted proposal, apps.partnerships):
Approved → Confirmed (no advance) → Active → Completed → production report →
owner's share due. Every change goes through act() in one transaction and
writes a line of history."""
import logging
import math
import uuid
from datetime import date

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.utils.translation import gettext_noop as N_

from apps.content.models import SiteSettings
from apps.notifications.services import Kind, english, wants
from apps.notifications.services import notify as notify_in_app
from apps.machines.models import Block, Machine

from .models import Agreement, Event, Message, Payment, Rental

log = logging.getLogger(__name__)
S = Rental.Status
ADVANCE_PERCENT = 40  # on-site rentals: 40% before start, 60% after the work


class RentalError(Exception):
    pass


# ---------- prices and dates ----------

def percent(amount, pct):
    """pct % of a paisa amount, rounded to the nearest paisa (as the prototype)."""
    return (amount * pct + 50) // 100


def charge(machine, start, end):
    """(unit, units, rate, total) for a fixed rental of machine from start to end."""
    days = (end - start).days + 1
    unit = machine.rate_unit
    units = {"hour": days * Rental.HOURS_PER_DAY, "day": days, "month": math.ceil(days / 30)}[unit]
    return unit, units, machine.rate, units * machine.rate


def schedule(rental):
    """[(kind, amount, due)]: off-site 100% before collection; on-site 40% advance, 60% after the work.
    A partnership has no advance: the owner's share is due after the production report."""
    K, D = Payment.Kind, Payment.Due
    if rental.is_partnership:
        return []
    if rental.mode == Rental.Mode.OFFSITE:
        return [(K.FULL, rental.total, D.BEFORE_START)]
    first = percent(rental.total, ADVANCE_PERCENT)
    return [(K.ADVANCE, first, D.BEFORE_START), (K.REMAINING, rental.total - first, D.AFTER_COMPLETION)]


def busy(machine, start, end, skip=None):
    """True when a confirmed or running rental, or a provider block, overlaps the dates."""
    rentals = Rental.objects.filter(machine=machine, status__in=Rental.BLOCKING).overlapping(start, end)
    if skip:
        rentals = rentals.exclude(pk=skip.pk)
    return rentals.exists() or Block.objects.filter(machine=machine, start__lte=end, end__gte=start).exists()


def why_not(machine, user):
    """Why this person cannot request a fixed rental of this machine, or "" when they can."""
    if not machine.fixed_on or not machine.rate:
        return _("This machine is offered only as a production partnership.")
    if machine.availability == Machine.Availability.UNAVAILABLE:
        return _("The owner has marked this machine as currently unavailable.")
    if not user.is_authenticated or not user.is_renter:
        return _("Only renter accounts can send rental requests.")
    if not getattr(user, "company", None):
        return _("Add your company profile before sending a request.")
    return ""


# ---------- creating a request ----------

@transaction.atomic
def create(machine, user, data):
    """A renter's request. data is the cleaned RentalForm."""
    machine = Machine.objects.select_for_update().get(pk=machine.pk)
    if not Machine.objects.listed().filter(pk=machine.pk).exists():
        raise RentalError(_("This machine is not in the marketplace."))
    problem = why_not(machine, user)
    if problem:
        raise RentalError(problem)
    start, end = data["start"], data["end"]
    if busy(machine, start, end):
        raise RentalError(_("The machine is not available on these dates."))
    unit, units, rate, total = charge(machine, start, end)
    rental = Rental.objects.create(
        machine=machine, renter=user.company, provider=machine.company, start=start, end=end,
        mode=data["mode"], location=data["location"], usage=data["usage"], notes=data.get("notes", ""),
        business=data["business"], contact=data["contact"], phone=data["phone"],
        unit=unit, units=units, rate=rate, total=total)
    _event(rental, S.PENDING, user, N_("Request sent"))
    return rental


# ---------- the agreement ----------

def _company(c):
    return {k: getattr(c, k) for k in ("name", "address", "district", "contact", "phone", "email", "reg_no",
                                       "license_no")}


# Agreement wording for partnerships (the prototype's METHOD and makeAgreement()).
PARTNERSHIP_TERMS = {
    "payment_method": N_("Production partnership. The owner's share is settled after the final production report"),
    "payment_date": N_("Within 15 days of the final production report"),
    "reporting": N_("The renter reports quantity produced, sales and agreed direct costs at completion"),
}
SHARE_METHOD = {
    "revenue": N_("Revenue share: the agreed percentage of the gross sales value of the finished products"),
    "profit": N_("Profit share: the agreed percentage of (revenue minus agreed direct costs: raw materials, labour, "
                 "electricity and operating, other agreed costs). Overheads are not deducted unless agreed"),
}


def make_agreement(rental, **changes):
    """A new agreement version from the rental and the machine's terms."""
    m, old = rental.machine, rental.agreement
    prev = old.terms if old else {}
    site = SiteSettings.load()
    plan = schedule(rental)
    before = sum(amount for _k, amount, due in plan if due == Payment.Due.BEFORE_START)
    terms = {
        "provider": _company(rental.provider), "renter": _company(rental.renter),
        "machine": f"{m.name} ({' '.join(x for x in (m.brand, m.model_no) if x)}{', ' + str(m.year) if m.year else ''})",
        "machine_id": f"MKR-M-{m.pk:05d}",
        "start": rental.start.isoformat(), "end": rental.end.isoformat(), "days": rental.days,
        "mode": rental.mode, "location": rental.location,
        "unit": rental.unit, "units": rental.units, "total": rental.total,
        "advance": before, "remaining": rental.total - before,
        "transport": m.t_transport, "operator": m.t_operator, "maintenance": m.t_maintenance,
        "damage": m.t_damage, "return": m.t_return,
        "cancellation": prev.get("cancellation") or site.cancellation_policy,
        "cancellation_bn": prev.get("cancellation_bn") or site.cancellation_policy_bn,
        "additional": prev.get("additional", rental.notes),
        "kind": rental.kind,
    }
    if rental.is_partnership:
        proposal = rental.partnership
        terms.update(PARTNERSHIP_TERMS, share_model=rental.share_model, share_pct=rental.share_display,
                     profit_method=SHARE_METHOD[rental.share_model], proposal=proposal.code,
                     project=proposal.project, product=proposal.product, quantity=proposal.quantity,
                     quantity_unit=proposal.unit, estimate_revenue=proposal.revenue,
                     estimate_costs=proposal.costs, estimate_share=proposal.owner_share)
    for key in ("transport", "operator", "maintenance", "damage", "return"):
        terms[key] = prev.get(key, terms[key])
    terms.update(changes)
    return Agreement.objects.create(rental=rental, version=(old.version + 1) if old else 1, terms=terms)


REVISABLE = ("transport", "operator", "maintenance", "damage", "return", "additional")


# ---------- every later step ----------

def _event(rental, status, actor, note=""):
    rental.status = status
    rental.save(update_fields=["status", "updated_at"])
    Event.objects.create(rental=rental, status=status, actor=actor, note=note)
    if rental.is_partnership and status in (S.COMPLETED, S.CANCELLED):
        from apps.partnerships.services import rental_ended  # the proposal follows its rental
        rental_ended(rental, status, actor, note)


def _text(data, key, required=True, limit=2000):
    value = str(data.get(key, "") or "").strip()[:limit]
    if required and not value:
        raise RentalError(_("Please fill in every required field."))
    return value


def _free(rental):
    if busy(rental.machine, rental.start, rental.end, skip=rental):
        raise RentalError(_("The machine is not available on these dates."))


def _approve(rental, user, note):
    _free(rental)
    make_agreement(rental)
    _event(rental, S.APPROVED, user, note)


def _confirm_if_paid(rental, user, note):
    if rental.status == S.PAYMENT_PENDING and not rental.payments.filter(
            due=Payment.Due.BEFORE_START).exclude(state=Payment.State.PAID).exists():
        _free(rental)
        _event(rental, S.CONFIRMED, user, note)


PAYMENT_METHODS = [N_("bKash"), N_("Nagad"), N_("Bank transfer"), N_("Card"), N_("Cash")]


@transaction.atomic
def act(rental, user, action, data):
    """Apply one action. Returns the text to tell the other company (or "")."""
    rental = Rental.objects.select_for_update().select_related("machine", "renter", "provider").get(pk=rental.pk)
    is_provider = rental.provider.user_id == user.pk
    is_renter = rental.renter.user_id == user.pk
    is_admin = user.is_platform_admin

    def only(who, statuses):
        allowed = {"provider": is_provider, "renter": is_renter, "party": is_provider or is_renter,
                   "admin": is_admin}[who]
        if not allowed:
            raise RentalError(_("You do not have access to this action."))
        if rental.status not in statuses:
            raise RentalError(_("This action is not allowed at the current status."))

    if action == "message":
        if not (is_provider or is_renter):
            raise RentalError(_("You do not have access to this action."))
        Message.objects.create(rental=rental, sender=user, body=_text(data, "body"))
        return gettext_lazy("New message")

    if action == "review":
        only("provider", [S.PENDING])
        _event(rental, S.UNDER_REVIEW, user)
        return gettext_lazy("Rental request under review")

    if action == "clarify":
        only("provider", Rental.OPEN)
        Message.objects.create(rental=rental, sender=user, body=_text(data, "body"))
        _event(rental, S.NEGOTIATION, user, N_("Clarification requested"))
        return gettext_lazy("The provider asked for clarification")

    if action == "accept":
        only("provider", Rental.OPEN)
        if rental.proposal:
            raise RentalError(_("Waiting for the renter to answer your proposal."))
        _approve(rental, user, N_("Approved by provider"))
        return gettext_lazy("Request approved. Please review and accept the agreement")

    if action == "reject":
        only("provider", Rental.OPEN)
        _event(rental, S.REJECTED, user, _text(data, "note", limit=500))
        return gettext_lazy("Your rental request was rejected")

    if action == "propose":
        only("provider", Rental.OPEN)
        start, end, total = data.get("start"), data.get("end"), data.get("total")
        if not (start and end and total):
            raise RentalError(_("Please fill in every required field."))
        if end < start:
            raise RentalError(_("End date must be on or after start date."))
        if start < timezone.localdate() or busy(rental.machine, start, end, skip=rental):
            raise RentalError(_("The machine is not available on these dates."))
        rental.proposal = {"start": start.isoformat(), "end": end.isoformat(), "total": total,
                           "note": _text(data, "note", required=False, limit=1000)}
        rental.save(update_fields=["proposal", "updated_at"])
        _event(rental, S.NEGOTIATION, user, N_("New terms proposed"))
        return gettext_lazy("The provider proposed new terms")

    if action in ("accept_proposal", "reject_proposal"):
        only("renter", [S.NEGOTIATION])
        if not rental.proposal:
            raise RentalError(_("There is no proposal to answer."))
        p, rental.proposal = rental.proposal, None
        if action == "reject_proposal":
            rental.save(update_fields=["proposal", "updated_at"])
            _event(rental, S.UNDER_REVIEW, user, N_("Renter rejected the proposal"))
            return gettext_lazy("The renter rejected your proposal")
        start, end = date.fromisoformat(p["start"]), date.fromisoformat(p["end"])
        if (start, end, p["total"]) != (rental.start, rental.end, rental.total):
            rental.start, rental.end, rental.total = start, end, p["total"]
            rental.unit, rental.units = Rental.Unit.AGREED, rental.days
        rental.save(update_fields=["proposal", "start", "end", "unit", "units", "total", "updated_at"])
        _approve(rental, user, N_("Renter accepted the proposal"))
        return gettext_lazy("The renter accepted your proposal. Please accept the agreement")

    if action == "revise":
        only("provider", [S.APPROVED])
        changes = {k: _text(data, k, required=(k != "additional"), limit=1000) for k in REVISABLE}
        make_agreement(rental, **changes)
        _event(rental, S.APPROVED, user, N_("Agreement revised"))
        return gettext_lazy("A new agreement version needs your acceptance")

    if action == "accept_agreement":
        only("party", [S.APPROVED])
        agreement = Agreement.objects.select_for_update().filter(rental=rental).order_by("-version").first()
        if str(data.get("version")) != str(agreement.version):
            raise RentalError(_("The agreement changed. Reload and review the latest version."))
        mine, other = (rental.provider, rental.renter) if is_provider else (rental.renter, rental.provider)
        if not mine.is_verified:
            raise RentalError(_("Your company must be verified before you can accept a rental agreement."))
        if not other.is_verified:
            raise RentalError(_("The other company is not verified yet, so the agreement cannot be completed."))
        column = "provider_at" if is_provider else "renter_at"
        if getattr(agreement, column):
            raise RentalError(_("You already accepted this version."))
        setattr(agreement, column, timezone.now())
        agreement.save(update_fields=[column])
        if not agreement.accepted:
            return gettext_lazy("The other party accepted the agreement")
        _free(rental)
        plan = schedule(rental)
        if not plan:
            _event(rental, S.CONFIRMED, user, N_("Both parties accepted. No advance agreed"))
            return gettext_lazy("Both parties accepted the agreement")
        for kind, amount, due in plan:
            state = Payment.State.DUE if due == Payment.Due.BEFORE_START else Payment.State.SCHEDULED
            Payment.objects.create(rental=rental, kind=kind, amount=amount, due=due, state=state)
        _event(rental, S.PAYMENT_PENDING, user, N_("Both parties accepted"))
        return gettext_lazy("Both parties accepted the agreement. Payment is now due")

    if action in ("pay", "receive"):
        # pay: the renter records a demo payment (demo mode only).
        # receive: the provider confirms money received outside MAKRON (bKash, bank, cash).
        if action == "pay":
            only("renter", [S.PAYMENT_PENDING, S.CONFIRMED, S.ACTIVE, S.COMPLETED])
            if not settings.DEMO_MODE:
                raise RentalError(_("Online payment is not available yet. Pay the provider directly; they confirm it here."))
        else:
            only("provider", [S.PAYMENT_PENDING, S.CONFIRMED, S.ACTIVE, S.COMPLETED])
        payment = Payment.objects.select_for_update().filter(rental=rental, pk=data.get("payment") or 0).first()
        if payment is None or payment.state != Payment.State.DUE:
            raise RentalError(_("This payment is not due."))
        method = data.get("method") if data.get("method") in PAYMENT_METHODS else "Other"
        reference = _text(data, "reference", required=False, limit=60)
        if action == "pay":
            reference = "DEMO-" + uuid.uuid4().hex[:10].upper()
        payment.state, payment.method, payment.reference = Payment.State.PAID, method, reference
        payment.paid_at, payment.recorded_by = timezone.now(), user
        payment.save()
        _confirm_if_paid(rental, user, N_("Demo payment recorded") if action == "pay" else N_("Payment received by provider"))
        return gettext_lazy("A demo payment was recorded") if action == "pay" else gettext_lazy("The provider confirmed your payment")

    if action == "start":
        only("provider", [S.CONFIRMED])
        if rental.payments.filter(due=Payment.Due.BEFORE_START).exclude(state=Payment.State.PAID).exists():
            raise RentalError(_("Required payment is not complete."))
        _event(rental, S.ACTIVE, user, N_("Machine handed over"))
        return gettext_lazy("Rental is now active")

    if action == "complete":
        only("provider", [S.ACTIVE])
        rental.payments.filter(state=Payment.State.SCHEDULED).update(state=Payment.State.DUE)
        _event(rental, S.COMPLETED, user, N_("Work finished"))
        return gettext_lazy("Rental completed")

    if action in ("report", "confirm_report", "correct_report"):
        # A partnership's final production report (the prototype's profit_report / profit_confirm).
        # The renter reports the amount the share is worked out from: revenue for a revenue
        # share, revenue minus the agreed direct costs for a profit share.
        if not rental.is_partnership:
            raise RentalError(_("This action is not allowed at the current status."))
        settled = bool(rental.report and rental.report.get("confirmed_at"))
        if action == "report":
            only("renter", [S.COMPLETED])
            if settled:
                raise RentalError(_("The report is already confirmed."))
            amount = data.get("amount")
            if amount is None or amount < 0:
                raise RentalError(_("Please fill in every required field."))
            rental.report = {"amount": amount, "note": _text(data, "note", required=False, limit=1000),
                             "at": timezone.now().isoformat()}
            rental.save(update_fields=["report", "updated_at"])
            Event.objects.create(rental=rental, status=rental.status, actor=user, note=N_("Production report submitted"))
            return gettext_lazy("A production report needs your confirmation")
        only("provider", [S.COMPLETED])
        if settled or not rental.report:
            raise RentalError(_("There is no report waiting for confirmation."))
        if action == "correct_report":
            Message.objects.create(rental=rental, sender=user, body=_text(data, "note", limit=1000))
            rental.report = None
            rental.save(update_fields=["report", "updated_at"])
            Event.objects.create(rental=rental, status=rental.status, actor=user, note=N_("Report returned for correction"))
            return gettext_lazy("The owner asked you to correct the production report")
        from apps.partnerships.models import share_of
        share = share_of(rental.report["amount"], rental.share_pct)
        rental.report = dict(rental.report, share=share, confirmed_at=timezone.now().isoformat())
        rental.total = share
        rental.save(update_fields=["report", "total", "updated_at"])
        if share:
            Payment.objects.create(rental=rental, kind=Payment.Kind.SHARE, amount=share,
                                   due=Payment.Due.AFTER_COMPLETION, state=Payment.State.DUE)
        Event.objects.create(rental=rental, status=rental.status, actor=user, note=N_("Report confirmed. Owner's share calculated"))
        return gettext_lazy("The owner confirmed your report. The owner's share is now due") if share \
            else gettext_lazy("The owner confirmed your report")

    if action == "cancel":
        reason = _text(data, "reason", limit=500)
        # An administrator may also cancel after confirmation; the history shows who did it.
        only("admin" if is_admin else "party", [*Rental.CANCELLABLE, S.CONFIRMED, S.ACTIVE] if is_admin
             else Rental.CANCELLABLE)
        rental.payments.exclude(state=Payment.State.PAID).update(state=Payment.State.VOID)
        rental.proposal = None
        rental.save(update_fields=["proposal", "updated_at"])
        _event(rental, S.CANCELLED, user, reason)
        return gettext_lazy("A rental was cancelled")

    raise RentalError(_("Unknown action."))


# ---------- dashboards ----------

def overview(company, provider):
    """Fixed-rental counts and the newest five for the provider or renter overview.
    Partnerships are counted from their proposals (apps.partnerships)."""
    rentals = Rental.objects.filter(kind=Rental.Kind.FIXED, **{"provider" if provider else "renter": company}) \
        .select_related("machine__category__industry", "renter", "provider").prefetch_related("machine__photos")
    return {"total": rentals.count(), "open": rentals.filter(status__in=Rental.OPEN).count(),
            "live": rentals.filter(status__in=Rental.LIVE).count(),
            "completed": rentals.filter(status=S.COMPLETED).count(), "recent": list(rentals[:5])}


# ---------- the machine side ----------

def machine_events(machine, since):
    """Rentals for the machine's calendar: reserved, rented and requested dates."""
    rows = machine.rentals.exclude(status__in=Rental.ENDED).filter(end__gte=since)
    kinds = {S.CONFIRMED: ("reserved", _("Reserved")), S.ACTIVE: ("active", _("Rented"))}
    out = []
    for r in rows:
        css, title = kinds.get(r.status, ("pending", _("Requested")))
        out.append({"title": str(title), "start": r.start.isoformat(), "end": r.calendar_end().isoformat(),
                    "allDay": True, "classNames": [f"ev-{css}"]})
    return out


def close_for_removal(machine, user):
    """Before a listing is removed: refuse while a rental is agreed or running,
    and decline the open requests."""
    if machine.rentals.filter(status__in=Rental.LIVE).exists():
        raise RentalError(_("This machine has an approved or active rental. Mark it Currently Unavailable instead of removing it."))
    for rental in machine.rentals.filter(Q(status__in=Rental.OPEN)):
        _event(rental, S.REJECTED, user, N_("The owner removed this listing"))
    from apps.partnerships.services import close_for_removal as close_proposals
    close_proposals(machine, user)


# ---------- telling the other company ----------

def notify(request, rental, text, actor):
    """Email the other company (both, when an administrator acted). A failed
    email is logged: the change itself is saved."""
    if not text:
        return
    users = [c.user for c in (rental.renter, rental.provider) if c.user_id != actor.pk]
    link = reverse("rentals:detail", args=[rental.pk])
    url = request.build_absolute_uri(link)
    kind = Kind.MESSAGES if english(text) == "New message" else Kind.REQUESTS
    for user in users:
        notify_in_app(user, text, link, kind)
        if not wants(user, kind):
            continue
        with translation.override(translation.get_language()):
            context = {"rental": rental, "user": user, "text": text, "url": url, "site": settings.SITE_NAME}
            subject = render_to_string("rentals/email/update_subject.txt", context).strip()
            body = render_to_string("rentals/email/update.txt", context)
        try:
            send_mail(subject, body, None, [user.email])
        except Exception:  # noqa: BLE001
            log.exception("Could not send the rental email for %s", rental.pk)
