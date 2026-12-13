"""Verification rules. Views call these; each raises VerificationError with a
message for the person when a step is not allowed."""
import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_noop as N_

from apps.notifications.services import Kind, admins, queue_link, wants
from apps.notifications.services import notify as notify_in_app

from .models import Company, Document, Event

log = logging.getLogger("makron")
S = Company.Status


class VerificationError(Exception):
    pass


def _log(company, status, actor, note="", checks=""):
    Event.objects.create(company=company, status=status, actor=actor, note=note, checks=checks)


def _locked(company):
    """The company row, locked for the rest of the transaction, so two
    decisions made at the same moment cannot both apply."""
    return Company.objects.select_for_update().get(pk=company.pk)


def doc_names(types):
    labels = dict(Document.Type.choices)
    return ", ".join(str(labels[t]) for t in types)


# ---------- company side ----------

def created(company, actor, by_admin=False):
    note = N_("Company details added by an administrator") if by_admin else N_("Company profile created")
    _log(company, S.UNVERIFIED, actor, note)


def edited_by_admin(company, admin):
    """An administrator corrected the details. The status stays as it is; the
    history records who changed what was reviewed."""
    _log(company, company.status, admin, N_("Details edited by an administrator"))


def identity_changed(company, before, actor):
    """Called after the company saved its details. Changing who the company is
    (name, numbers, address) after submitting means the administrator has to
    look again: a verified company loses its badge, a waiting one goes back to
    the start of the queue."""
    changed = [f for f in Company.IDENTITY_FIELDS if (before.get(f) or "") != (getattr(company, f) or "")]
    if not changed or company.status not in (S.VERIFIED, S.PENDING, S.UNDER_REVIEW):
        return False
    company.status = S.UNVERIFIED if company.status == S.VERIFIED else S.PENDING
    company.save(update_fields=["status", "updated_at"])
    _log(company, company.status, actor, N_("Identity details were changed by the company"))
    return True


@transaction.atomic
def submit(company, actor):
    company = _locked(company)
    if company.status in (S.PENDING, S.UNDER_REVIEW):
        raise VerificationError(_("Your verification request is already with the administrator."))
    if company.status == S.VERIFIED:
        raise VerificationError(_("Your company is already verified."))
    missing = company.missing_doc_types()
    if missing:
        raise VerificationError(_("Upload these documents before submitting: %(docs)s") % {"docs": doc_names(missing)})
    company.status, company.review_note, company.submitted_at = S.PENDING, "", timezone.now()
    company.save(update_fields=["status", "review_note", "submitted_at", "updated_at"])
    _log(company, S.PENDING, actor, N_("Submitted for verification"))
    admins(N_("A company is waiting for verification"), queue_link(company))
    return company


# ---------- administrator side ----------

@transaction.atomic
def start_review(company, admin):
    company = _locked(company)
    if company.status != S.PENDING:
        raise VerificationError(_("Only a pending application can be taken under review."))
    company.status, company.reviewed_at = S.UNDER_REVIEW, timezone.now()
    company.save(update_fields=["status", "reviewed_at", "updated_at"])
    _log(company, S.UNDER_REVIEW, admin)
    return company


@transaction.atomic
def approve(company, admin, checks, note=""):
    company = _locked(company)
    if company.status not in (S.PENDING, S.UNDER_REVIEW):
        if company.status == S.INFO_REQUESTED:
            raise VerificationError(_("Waiting for the company to send the requested information."))
        raise VerificationError(_("This application is not waiting for a decision."))
    needed = company.checklist()
    if any(k not in checks for k in needed):
        raise VerificationError(_("Confirm every item on the checklist before approving."))
    missing = company.missing_doc_types()
    if missing:
        raise VerificationError(_("Required documents are missing or were rejected: %(docs)s") % {"docs": doc_names(missing)})
    if company.status == S.PENDING:
        _log(company, S.UNDER_REVIEW, admin)
    # Approving accepts the required documents that were still waiting.
    company.documents.filter(doc_type__in=company.required_doc_types(), review=Document.Review.PENDING) \
        .update(review=Document.Review.ACCEPTED)
    company.status, company.review_note, company.reviewed_at = S.VERIFIED, "", timezone.now()
    company.save(update_fields=["status", "review_note", "reviewed_at", "updated_at"])
    _log(company, S.VERIFIED, admin, note.strip(), ",".join(needed))
    return company


@transaction.atomic
def request_info(company, admin, note):
    company = _locked(company)
    if company.status not in (S.PENDING, S.UNDER_REVIEW):
        raise VerificationError(_("This application is not waiting for a decision."))
    note = note.strip()
    if not note:
        raise VerificationError(_("Say which information is needed."))
    company.status, company.review_note, company.reviewed_at = S.INFO_REQUESTED, note, timezone.now()
    company.save(update_fields=["status", "review_note", "reviewed_at", "updated_at"])
    _log(company, S.INFO_REQUESTED, admin, note)
    return company


@transaction.atomic
def reject(company, admin, note):
    """Reject an application, or revoke the approval of a verified company."""
    company = _locked(company)
    if company.status not in (*Company.WAITING, S.VERIFIED):
        raise VerificationError(_("This company has no request to reject."))
    note = note.strip()
    if not note:
        raise VerificationError(_("Give a reason so the company can correct it."))
    company.status, company.review_note, company.reviewed_at = S.REJECTED, note, timezone.now()
    company.save(update_fields=["status", "review_note", "reviewed_at", "updated_at"])
    _log(company, S.REJECTED, admin, note)
    return company


@transaction.atomic
def review_document(document, admin, accepted, note=""):
    company = _locked(document.company)
    if company.status != S.UNDER_REVIEW:
        raise VerificationError(_("Start the review before deciding on documents."))
    note = note.strip()
    if not accepted and not note:
        raise VerificationError(_("Give a reason so the company can correct it."))
    document.review = Document.Review.ACCEPTED if accepted else Document.Review.REJECTED
    document.note = "" if accepted else note
    document.save(update_fields=["review", "note"])
    user = company.user
    notify_in_app(user, N_("A verification document was reviewed"),
                  reverse(f"workspace:{user.space}", args=["company-profile" if user.is_provider else "profile"]),
                  Kind.VERIFICATION)
    return document


# ---------- telling the company ----------

def notify(request, company):
    """Email the company's account about its new status. A failed email is
    logged, not shown: the decision itself is already saved."""
    user = company.user
    link = reverse(f"workspace:{user.space}", args=["company-profile" if user.is_provider else "profile"])
    notify_in_app(user, N_("Your company verification status changed"), link, Kind.VERIFICATION)
    if not wants(user, Kind.VERIFICATION):
        return
    url = request.build_absolute_uri(link)
    with translation.override(translation.get_language()):
        context = {"company": company, "user": user, "url": url, "site": settings.SITE_NAME}
        subject = render_to_string("companies/email/status_subject.txt", context).strip()
        body = render_to_string("companies/email/status.txt", context)
    try:
        send_mail(subject, body, None, [user.email])
    except Exception:  # noqa: BLE001  (SMTP problems must not undo the decision)
        log.exception("Could not send the verification email for company %s", company.pk)
