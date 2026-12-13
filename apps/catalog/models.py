"""Industries and machine categories. Administrators manage them in the
MAKRON panel (/admin/categories/); each name has English and Bangla text."""
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.i18n import localized

from .icons import ICON_CHOICES, icon_path


class Industry(models.Model):
    name = models.CharField(_("Name (English)"), max_length=80, unique=True)
    name_bn = models.CharField(_("Name (Bangla)"), max_length=80, blank=True)
    icon = models.CharField(_("Icon"), max_length=20, choices=ICON_CHOICES, default="general")
    order = models.PositiveSmallIntegerField(_("Order"), default=0, help_text=_("Smaller numbers come first."))
    is_active = models.BooleanField(_("Shown on the site"), default=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "industries"

    def __str__(self):
        return self.label

    @property
    def label(self):
        return localized(self, "name")

    @property
    def icon_path(self):
        return icon_path(self.icon)


class Category(models.Model):
    industry = models.ForeignKey(Industry, on_delete=models.CASCADE, related_name="categories",
                                 verbose_name=_("Industry"))
    name = models.CharField(_("Name (English)"), max_length=80)
    name_bn = models.CharField(_("Name (Bangla)"), max_length=80, blank=True)
    order = models.PositiveSmallIntegerField(_("Order"), default=0, help_text=_("Smaller numbers come first."))
    is_active = models.BooleanField(_("Shown on the site"), default=True)

    class Meta:
        ordering = ["industry__order", "industry__name", "order", "name"]
        verbose_name_plural = "categories"
        constraints = [models.UniqueConstraint(fields=["industry", "name"], name="category_name_unique_in_industry")]

    def __str__(self):
        return self.label

    @property
    def label(self):
        return localized(self, "name")
