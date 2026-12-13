"""One-time codes that prove a user owns an email address or phone number.

A code is 6 digits, lasts 10 minutes, allows 5 wrong tries, and a new one can be
sent once a minute. Only a keyed hash of the code is stored.
"""
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext as _

from .models import ContactCode
from .sms import SMSUnavailable, send_sms, sms_enabled

CODE_TTL = timedelta(minutes=10)
RESEND_AFTER = timedelta(seconds=60)
MAX_ATTEMPTS = 5

EMAIL, PHONE = ContactCode.Channel.EMAIL, ContactCode.Channel.PHONE


class CodeError(Exception):
    """A message to show the user."""


def _hash(user_id, channel, target, code):
    return salted_hmac("makron.contact-code", f"{user_id}:{channel}:{target}:{code}").hexdigest()


def _target(user, channel):
    return user.email if channel == EMAIL else user.phone


def is_verified(user, channel):
    return user.email_verified if channel == EMAIL else user.phone_verified


def seconds_until_resend(user, channel):
    last = ContactCode.objects.filter(user=user, channel=channel).first()
    if not last:
        return 0
    wait = (last.created_at + RESEND_AFTER - timezone.now()).total_seconds()
    return max(0, int(wait) + 1) if wait > 0 else 0


def issue(user, channel):
    """Create a new code and send it. Raises CodeError with a user-facing message."""
    target = _target(user, channel)
    if not target:
        raise CodeError(_("Add a phone number first."))
    if is_verified(user, channel):
        raise CodeError(_("Already verified."))
    if channel == PHONE and not sms_enabled():
        raise CodeError(_("Phone verification by SMS is not available yet."))
    wait = seconds_until_resend(user, channel)
    if wait:
        raise CodeError(_("Please wait %(seconds)s seconds before asking for a new code.") % {"seconds": wait})

    code = f"{secrets.randbelow(10 ** 6):06d}"
    now = timezone.now()
    ContactCode.objects.filter(user=user, channel=channel, used_at__isnull=True).update(used_at=now)
    ContactCode.objects.create(user=user, channel=channel, target=target, code_hash=_hash(user.pk, channel, target, code),
                               created_at=now, expires_at=now + CODE_TTL)
    context = {"code": code, "minutes": int(CODE_TTL.total_seconds() // 60), "user": user, "site_name": settings.SITE_NAME}
    if channel == EMAIL:
        send_mail(
            subject=_("Your MAKRON verification code: %(code)s") % {"code": code},
            message=render_to_string("accounts/email/verify_code.txt", context),
            from_email=None,
            recipient_list=[target],
        )
    else:
        try:
            send_sms(target, _("MAKRON verification code: %(code)s. It expires in %(minutes)s minutes.") % context)
        except SMSUnavailable:
            raise CodeError(_("Phone verification by SMS is not available yet."))
    return target


def confirm(user, channel, code):
    """Check a code; on success mark the email or phone as verified. Raises CodeError."""
    code = "".join(ch for ch in str(code or "") if ch.isdigit())
    target = _target(user, channel)
    record = ContactCode.objects.filter(user=user, channel=channel, used_at__isnull=True).first()
    now = timezone.now()
    if not record or record.target != target or record.expires_at < now:
        raise CodeError(_("This code has expired. Ask for a new one."))
    if record.attempts >= MAX_ATTEMPTS:
        raise CodeError(_("Too many wrong codes. Ask for a new one."))
    if not constant_time_compare(record.code_hash, _hash(user.pk, channel, target, code)):
        record.attempts += 1
        record.save(update_fields=["attempts"])
        raise CodeError(_("Incorrect code"))
    record.used_at = now
    record.save(update_fields=["used_at"])
    field = "email_verified_at" if channel == EMAIL else "phone_verified_at"
    setattr(user, field, now)
    user.save(update_fields=[field])
