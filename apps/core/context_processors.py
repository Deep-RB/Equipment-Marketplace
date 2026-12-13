from django.conf import settings
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.content.models import SiteSettings

from .i18n import localized
from .vendor import LIBRARIES, words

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
    ("analytics:impact", _("SDG 9 Impact")),
    ("core:contact", _("Contact")),
]


# Used until an administrator fills these in under Platform settings.
DEFAULT_FOOTER = _("MAKRON is a shared manufacturing infrastructure platform that connects factories with unused "
                   "machinery to businesses that need manufacturing equipment.")
DEFAULT_INTRO = _("Access the machines you need. Share the capacity you have. Now, what are we building?")


def _links(items, current):
    out = []
    for name, label in items:
        url = reverse(name)
        out.append({"url": url, "label": label, "on": url == current})
    return out


def _tabbar(user, current):
    """Bottom bar on phones: (url, icon, label), as in the prototype."""
    home, explore = reverse("core:home"), reverse("core:explore")
    if not user.is_authenticated:
        items = [(home, "⌂", _("Home")), (explore, "⌕", _("Explore")),
                 (reverse("core:how"), "✦", _("How It Works")), (reverse("accounts:login"), "◉", _("Login"))]
    else:
        space = user.space
        ws = lambda section: reverse(f"workspace:{space}", args=[section])  # noqa: E731
        if user.is_platform_admin:
            middle = [(ws("providers"), "✓", _("Providers")), (ws("renters"), "✓", _("Renters"))]
        else:
            middle = [(ws("requests"), "⇄", _("Requests")), (ws("proposals"), "◉", _("Proposals"))]
        items = [(home, "⌂", _("Home")), (explore, "⌕", _("Explore")), *middle, (user.home_url, "▦", _("Dashboard"))]
    return [{"url": u, "icon": i, "label": l, "on": u == current} for u, i, l in items]


def site(request):
    current = request.path
    user = getattr(request, "user", None)
    site_settings = SiteSettings.load()
    return {
        "SITE_NAME": settings.SITE_NAME,
        "SITE_TAGLINE": settings.SITE_TAGLINE,
        "CONTACT_EMAIL": site_settings.contact_email or settings.CONTACT_EMAIL,
        "site_settings": site_settings,
        "footer_text": localized(site_settings, "footer_text") or DEFAULT_FOOTER,
        "home_intro": localized(site_settings, "home_intro") or DEFAULT_INTRO,
        "DEMO_MODE": settings.DEMO_MODE,
        "demo_roles": [("provider", _("Provider")), ("renter", _("Renter")), ("admin", _("Admin"))],
        "nav_primary": _links(PRIMARY, current),
        "nav_all": _links(SECONDARY, current),
        "tabbar": _tabbar(user, current) if user is not None else [],
        "ui_text": words(),
        "VENDOR": LIBRARIES,
    }
