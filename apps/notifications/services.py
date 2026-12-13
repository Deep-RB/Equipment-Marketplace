"""Recording notifications. Each preference on the Settings page turns one kind
off, in the app and by email (the prototype's prefKey)."""
from django.urls import reverse
from django.utils import translation

from apps.accounts.models import User

from .models import Notification

Kind = Notification.Kind
PREFERENCE = {Kind.REQUESTS: "notify_requests", Kind.PROPOSALS: "notify_proposals",
              Kind.VERIFICATION: "notify_verification", Kind.MESSAGES: "notify_messages"}


def wants(user, kind):
    """Whether the person wants this kind of update (in the app and by email)."""
    field = PREFERENCE.get(kind)
    return not field or getattr(user, field, True)


def english(text):
    """The English text of a (lazy) translatable string, stored so each reader
    sees it in their own language."""
    with translation.override("en"):
        return str(text)


def notify(user, text, link="", kind=Kind.OTHER):
    """Record one notification, unless the person turned this kind off."""
    if not user or not user.is_active or not wants(user, kind):
        return None
    return Notification.objects.create(user=user, kind=kind, text=english(text)[:200], link=link[:300])


def admins(text, link="", kind=Kind.OTHER):
    for user in User.objects.filter(role=User.Role.ADMIN, is_active=True):
        notify(user, text, link, kind)


def queue_link(company):
    """The administrator's verification queue for a company's role."""
    return reverse("workspace:admin", args=["providers" if company.user.is_provider else "renters"])
