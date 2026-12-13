"""What can happen to a listing, in one place: create, edit, publish, remove,
and the administrator's approval."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop

from apps.content.models import SiteSettings
from apps.notifications.services import notify as notify_in_app

from .models import Machine, MachinePhoto

log = logging.getLogger(__name__)


class ListingError(Exception):
    pass


def needs_approval():
    return SiteSettings.load().machines_need_approval


@transaction.atomic
def save_listing(form, company):
    """Save the provider's form with its photos. A new listing waits for an
    administrator when the platform asks for that; a rejected one goes back
    to the queue when it is edited. A listing of an unverified company stays
    out of the marketplace (see Machine.objects.listed) until the company is
    verified, then appears without another step."""
    machine = form.save(commit=False)
    new = machine.pk is None
    if new:
        machine.company = company
        machine.status = Machine.Status.PENDING if needs_approval() else Machine.Status.APPROVED
        machine.is_published = True
    elif machine.status == Machine.Status.REJECTED:
        machine.status = Machine.Status.PENDING if needs_approval() else Machine.Status.APPROVED
        machine.review_note = ""
    machine.save()
    remove = form.cleaned_data.get("remove_photos") or []
    if remove:
        for photo in machine.photos.filter(pk__in=remove):
            photo.delete()
    last = machine.photos.count()
    for index, image in enumerate(form.cleaned_data.get("new_photos") or [], start=last):
        MachinePhoto.objects.create(machine=machine, image=image, order=index)
    return machine, new


def publish(machine, on):
    if on and not machine.company.is_verified:
        raise ListingError(_("Your company must be verified before a listing can be published."))
    machine.is_published = on
    machine.save(update_fields=["is_published", "updated_at"])


def remove(machine):
    """Take a listing off the marketplace and out of My Equipment. The record
    stays, because rental requests (from Phase 5) point to it."""
    machine.is_removed = True
    machine.is_published = False
    machine.save(update_fields=["is_removed", "is_published", "updated_at"])
    machine.saved_by.all().delete()


@transaction.atomic
def decide(machine, approve, note=""):
    machine = Machine.objects.select_for_update().get(pk=machine.pk)
    if machine.is_removed:
        raise ListingError(_("This listing was removed by its provider."))
    if not approve and not note.strip():
        raise ListingError(_("Give a reason so the provider can correct it."))
    machine.status = Machine.Status.APPROVED if approve else Machine.Status.REJECTED
    machine.review_note = note.strip()
    machine.reviewed_at = timezone.now()
    machine.save(update_fields=["status", "review_note", "reviewed_at", "updated_at"])
    return machine


def notify(request, machine):
    """Email the provider about the administrator's decision. A failed email is
    logged, not shown: the decision itself is saved."""
    user = machine.company.user
    link = reverse("machines:detail", args=[machine.pk])
    notify_in_app(user, gettext_noop("Your machine listing status changed"), link)
    url = request.build_absolute_uri(link)
    with translation.override(translation.get_language()):
        context = {"machine": machine, "user": user, "url": url, "site": settings.SITE_NAME}
        subject = render_to_string("machines/email/decision_subject.txt", context).strip()
        body = render_to_string("machines/email/decision.txt", context)
    try:
        send_mail(subject, body, None, [user.email])
    except Exception:  # noqa: BLE001  (SMTP problems must not undo the decision)
        log.exception("Could not send the listing decision email for machine %s", machine.pk)
