"""The production partnership workflow, as in the prototype
(demo/server.ts: proposalAction()).

Pending Review → Under Review → Negotiation (the renter revises and it goes
back to Pending Review) → Approved; Rejected or Withdrawn on the way. Approving
makes a partnership rental at Approved with agreement version 1; the proposal
then shows Completed or Cancelled when that rental does."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.utils.translation import gettext_noop as N_

from apps.machines.models import Machine
from apps.notifications.services import Kind, wants
from apps.notifications.services import notify as notify_in_app
from apps.rentals import services as rentals
from apps.rentals.models import Event, Rental

from .models import Proposal, ProposalEvent

log = logging.getLogger(__name__)
S = Proposal.Status
PartnershipError = rentals.RentalError


def why_not(machine, user):
    """Why this person cannot propose a partnership on this machine, or "" when they can."""
    if not machine.partner_on:
        return _("The owner has not opened this machine for production partnerships.")
    if machine.availability == Machine.Availability.UNAVAILABLE:
        return _("The owner has marked this machine as currently unavailable.")
    if not user.is_authenticated or not user.is_renter:
        return _("Only renter accounts can submit proposals.")
    if not getattr(user, "company", None):
        return _("Add your company profile before sending a request.")
    return ""


def allowed_models(machine):
    """The sharing models the owner accepts."""
    if machine.share_model in (Proposal.Model.REVENUE, Proposal.Model.PROFIT):
        return [machine.share_model]
    return [Proposal.Model.REVENUE, Proposal.Model.PROFIT]


FIELDS = ("business", "contact", "phone", "location", "project", "product", "description", "quantity", "unit",
          "duration", "start", "end", "model", "pct", "revenue", "raw", "labour", "power", "other")


def _event(proposal, status, actor, note=""):
    proposal.status = status
    if note:
        proposal.note = note
    proposal.save(update_fields=["status", "note", "updated_at"])
    ProposalEvent.objects.create(proposal=proposal, status=status, actor=actor, note=note)


@transaction.atomic
def create(machine, user, data):
    """A renter's proposal. data is the cleaned ProposalForm."""
    machine = Machine.objects.select_for_update().get(pk=machine.pk)
    if not Machine.objects.listed().filter(pk=machine.pk).exists():
        raise PartnershipError(_("This machine is not in the marketplace."))
    problem = why_not(machine, user)
    if problem:
        raise PartnershipError(problem)
    if data["model"] not in allowed_models(machine):
        raise PartnershipError(_("This owner accepts revenue share only.") if machine.share_model == "revenue"
                               else _("This owner accepts profit share only."))
    proposal = Proposal.objects.create(machine=machine, renter=user.company, provider=machine.company,
                                       **{k: data[k] for k in FIELDS})
    ProposalEvent.objects.create(proposal=proposal, status=S.PENDING_REVIEW, actor=user, note=N_("Proposal submitted"))
    return proposal


@transaction.atomic
def act(proposal, user, action, data):
    """Apply one action. Returns the text to tell the other company (or "")."""
    proposal = Proposal.objects.select_for_update().select_related("machine", "renter", "provider").get(pk=proposal.pk)
    is_provider = proposal.provider.user_id == user.pk
    note = str(data.get("note", "") or "").strip()[:1000]

    def only(provider, statuses):
        if not (is_provider if provider else proposal.renter.user_id == user.pk):
            raise PartnershipError(_("You do not have access to this action."))
        if proposal.status not in statuses:
            raise PartnershipError(_("This action is not allowed at the current status."))

    if action == "review":
        only(True, [S.PENDING_REVIEW])
        _event(proposal, S.UNDER_REVIEW, user)
        return gettext_lazy("Your partnership proposal is under review")

    if action == "negotiate":
        only(True, Proposal.OPEN)
        if not note:
            raise PartnershipError(_("Explain what you would like to change."))
        _event(proposal, S.NEGOTIATION, user, note)
        return gettext_lazy("The equipment owner asked to negotiate your proposal")

    if action == "reject":
        only(True, Proposal.OPEN)
        _event(proposal, S.REJECTED, user, note)
        return gettext_lazy("Your partnership proposal was rejected")

    if action == "accept":
        only(True, Proposal.OPEN)
        machine = proposal.machine
        if rentals.busy(machine, proposal.start, proposal.end):
            raise PartnershipError(_("The machine is not available on these dates."))
        offsite = machine.mode == Machine.Mode.OFFSITE
        rental = Rental.objects.create(
            kind=Rental.Kind.PARTNERSHIP, machine=machine, renter=proposal.renter, provider=proposal.provider,
            start=proposal.start, end=proposal.end, mode=Rental.Mode.OFFSITE if offsite else Rental.Mode.ONSITE,
            location=proposal.location if offsite else machine.place, usage=proposal.product,
            notes=proposal.description, business=proposal.business, contact=proposal.contact, phone=proposal.phone,
            unit=Rental.Unit.SHARE, units=proposal.days, rate=0, total=0,
            share_model=proposal.model, share_pct=proposal.pct, status=Rental.Status.APPROVED)
        proposal.rental = rental
        proposal.save(update_fields=["rental"])
        _event(proposal, S.APPROVED, user, note or N_("Accepted by the equipment owner"))
        rentals.make_agreement(rental)
        Event.objects.create(rental=rental, status=Rental.Status.APPROVED, actor=user,
                             note=N_("Partnership proposal accepted"))
        return gettext_lazy("Your partnership proposal was accepted. Review and accept the agreement")

    if action == "revise":
        only(False, [S.NEGOTIATION])
        if data["model"] not in allowed_models(proposal.machine):
            raise PartnershipError(_("Choose the sharing model you accept."))
        for key in ("start", "end", "pct", "revenue", "raw", "labour", "power", "other"):
            setattr(proposal, key, data[key])
        proposal.save()
        _event(proposal, S.PENDING_REVIEW, user, note or N_("Proposal revised"))
        return gettext_lazy("A partnership proposal was revised")

    if action == "withdraw":
        only(False, Proposal.OPEN)
        _event(proposal, S.WITHDRAWN, user, note)
        return gettext_lazy("A partnership proposal was withdrawn")

    raise PartnershipError(_("Unknown action."))


def rental_ended(rental, status, actor, note=""):
    """The partnership rental was completed or cancelled: the proposal follows it."""
    proposal = Proposal.objects.filter(rental=rental).first()
    if proposal is not None:
        _event(proposal, S.COMPLETED if status == Rental.Status.COMPLETED else S.CANCELLED, actor, note)


def close_for_removal(machine, user):
    """The listing is being removed: decline the proposals still waiting."""
    for proposal in machine.proposals.filter(status__in=Proposal.OPEN):
        _event(proposal, S.REJECTED, user, N_("The owner removed this listing"))


# ---------- dashboards ----------

def overview(company, provider):
    """Proposal counts and the newest five for the overviews."""
    proposals = Proposal.objects.filter(**{"provider" if provider else "renter": company}) \
        .select_related("machine__category__industry", "renter", "provider").prefetch_related("machine__photos")
    return {"total": proposals.count(), "open": proposals.filter(status__in=Proposal.OPEN).count(),
            "active": proposals.filter(status=S.APPROVED).count(),
            "completed": proposals.filter(status=S.COMPLETED).count(), "recent": list(proposals[:5])}


# ---------- telling the other company ----------

def notify(request, proposal, text, actor):
    """Email the other company. A failed email is logged: the change itself is saved."""
    if not text:
        return
    users = [c.user for c in (proposal.renter, proposal.provider) if c.user_id != actor.pk]
    link = reverse("partnerships:detail", args=[proposal.pk])
    url = request.build_absolute_uri(link)
    for user in users:
        notify_in_app(user, text, link, Kind.PROPOSALS)
        if not wants(user, Kind.PROPOSALS):
            continue
        with translation.override(translation.get_language()):
            context = {"proposal": proposal, "user": user, "text": text, "url": url, "site": settings.SITE_NAME}
            subject = render_to_string("partnerships/email/update_subject.txt", context).strip()
            body = render_to_string("partnerships/email/update.txt", context)
        try:
            send_mail(subject, body, None, [user.email])
        except Exception:  # noqa: BLE001
            log.exception("Could not send the proposal email for %s", proposal.pk)
