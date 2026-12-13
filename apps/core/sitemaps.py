"""sitemap.xml: the public pages and every machine listed in the marketplace."""
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from apps.machines.models import Machine

PUBLIC_PAGES = ["core:home", "core:explore", "core:industries", "core:how", "core:about", "core:contact",
                "analytics:impact", "accounts:register"]


class PageSitemap(Sitemap):
    changefreq = "weekly"

    def items(self):
        return PUBLIC_PAGES

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return 1.0 if item == "core:home" else 0.8 if item == "core:explore" else 0.5


class MachineSitemap(Sitemap):
    changefreq = "daily"
    priority = 0.7
    limit = 1000

    def items(self):
        return Machine.objects.listed().order_by("pk")

    def lastmod(self, machine):
        return machine.updated_at


SITEMAPS = {"pages": PageSitemap, "machines": MachineSitemap}
