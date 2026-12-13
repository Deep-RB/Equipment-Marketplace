from django.db import models
from django.utils.translation import gettext_lazy as _


class ChatLog(models.Model):
    """One question to the assistant. No account or network address is kept,
    and the question is stored with emails and long numbers masked."""

    class Outcome(models.TextChoices):
        MATCHED = "matched", _("Machines recommended")
        CLARIFY = "clarify", _("Asked a follow-up")
        NONE = "none", _("Nothing suitable")
        INFO = "info", _("Information answer")

    query = models.CharField(max_length=200)
    lang = models.CharField(max_length=2, default="en")
    engine = models.CharField(max_length=10, default="rules")
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    industry = models.CharField(max_length=60, blank=True)
    category = models.CharField(max_length=60, blank=True)
    results = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.query
