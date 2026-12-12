from django.conf import settings
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .constants import INDUSTRIES

# Main links: (url name, label). The top bar shows PRIMARY; the full-screen menu and
# the footer show PRIMARY + SECONDARY.
PRIMARY = [
    ("core:explore", _("Machines")),
    ("core:industries", _("Industries")),
    ("core:how", _("How it works")),
    ("core:about", _("About")),
]
SECONDARY = [
    ("core:home", _("Home")),
    ("core:explore", _("Explore Machines")),
    ("core:industries", _("Industries")),
    ("core:how", _("How It Works")),
    ("core:about", _("About")),
    ("core:contact", _("Contact")),
]


def _links(items, current):
    out = []
    for name, label in items:
        url = reverse(name)
        out.append({"url": url, "label": label, "on": url == current})
    return out


def site(request):
    current = request.path
    return {
        "SITE_NAME": settings.SITE_NAME,
        "SITE_TAGLINE": settings.SITE_TAGLINE,
        "CONTACT_EMAIL": settings.CONTACT_EMAIL,
        "nav_primary": _links(PRIMARY, current),
        "nav_all": _links(SECONDARY, current),
        "industry_names": list(INDUSTRIES),
    }
