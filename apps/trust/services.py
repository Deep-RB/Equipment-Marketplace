"""Writing reviews and disputes, and the administrator's decisions
(the prototype's demo/server.ts: action rate / dispute, admin hide_review,
restore_review, delete_review, dispute)."""
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop as N_

from apps.notifications.services import Kind, admins, notify
from apps.rentals import services as rentals
from apps.rentals.models import Rental

from .models import Dispute


class TrustError(Exception):
    pass


def party(rental, user):
    """'provider', 'renter' or None."""
    if rental.provider.user_id == user.pk:
        return "provider"
    if rental.renter.user_id == user.pk:
        return "renter"
    return None


def can_review(rental, user):
    return (rental.status == Rental.Status.COMPLETED and party(rental, user) is not None
            and not rental.reviews.filter(author=user).exists())


def _rental_link(rental):
    return reverse("rentals:detail", args=[rental.pk])


def _reviews_link(user):
    return reverse(f"workspace:{user.space}", args=["reviews"])


@transaction.atomic
def write_review(rental, user, form):
    side = party(rental, user)
    if side is None:
        raise TrustError(_("You do not have access to this action."))
    if rental.status != Rental.Status.COMPLETED:
        raise TrustError(_("This action is not allowed at the current status."))
    if rental.reviews.filter(author=user).exists():
        raise TrustError(_("You already reviewed this rental."))
    review = form.save(commit=False)
    other = rental.renter if side == "provider" else rental.provider
    review.rental, review.machine, review.author, review.target = rental, rental.machine, user, other.user
    review.by_provider = side == "provider"
    review.save()
    notify(other.user, N_("You received a review"), _rental_link(rental), Kind.REQUESTS)
    return review


def own_review(review, user):
    if review.author_id != user.pk:
        raise TrustError(_("Review not found."))
    if review.hidden:
        raise TrustError(_("An administrator hid this review, so it cannot be changed."))
    return review


def edit_review(review, user, form):
    own_review(review, user)
    review = form.save(commit=False)
    review.updated_at = timezone.now()
    review.save()
    return review


def delete_review(review, user):
    own_review(review, user).delete()


@transaction.atomic
def open_dispute(rental, user, form):
    """A party reports a problem, or asks to cancel after payment."""
    if party(rental, user) is None:
        raise TrustError(_("You do not have access to this action."))
    data = form.cleaned_data
    if data["category"] == Dispute.Category.CANCELLATION and rental.status != Rental.Status.CONFIRMED:
        raise TrustError(_("This action is not allowed at the current status."))
    dispute = form.save(commit=False)
    dispute.rental, dispute.author = rental, user
    upload = data.get("evidence")
    if upload:
        dispute.evidence, dispute.evidence_name = upload, upload.name[:200]
        dispute.evidence_type = form.content_type
    dispute.save()
    other = rental.renter if party(rental, user) == "provider" else rental.provider
    notify(other.user, N_("A dispute or cancellation request was opened"), _rental_link(rental), Kind.REQUESTS)
    admins(N_("A dispute needs review"), reverse("workspace:admin", args=["disputes"]))
    return dispute


@transaction.atomic
def decide(dispute, admin, form):
    """Save the administrator's decision; optionally cancel the booking."""
    dispute = form.save(commit=False)
    dispute.decided_by = admin
    dispute.save()
    rental = dispute.rental
    if form.cleaned_data.get("cancel_booking") and rental.status in Rental.BLOCKING:
        rentals.act(rental, admin, "cancel", {"reason": _("Cancelled by administrator")})
    for company in (rental.renter, rental.provider):
        notify(company.user, N_("A dispute was updated"), _rental_link(rental), Kind.REQUESTS)
    return dispute


def set_visibility(review, hidden, reason=""):
    if hidden and not reason.strip():
        raise TrustError(_("Give a reason for hiding the review."))
    review.hidden, review.hidden_reason = hidden, reason.strip()[:300] if hidden else ""
    review.save(update_fields=["hidden", "hidden_reason"])
    notify(review.author, N_("An administrator changed the visibility of your review"), _reviews_link(review.author))
