"""In-app notifications (the prototype's notifications table and Notifications
page, makron/web/src/dash.tsx and demo/server.ts: notify)."""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Notification(models.Model):
    class Kind(models.TextChoices):
        REQUESTS = "requests", _("Rental request updates")
        PROPOSALS = "proposals", _("Partnership proposal updates")
        VERIFICATION = "verification", _("Verification status changes")
        MESSAGES = "messages", _("New messages")
        OTHER = "other", _("Other")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.OTHER)
    text = models.CharField(max_length=200, help_text="English; shown in the reader's language.")
    link = models.CharField(max_length=300, blank=True, help_text="A path on this site.")
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return self.text

    @property
    def is_read(self):
        return self.read_at is not None
