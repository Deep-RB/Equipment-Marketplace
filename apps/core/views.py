from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .constants import (
    BANNERS, FAQ, FEATURES, HERO_PILLS, INDUSTRIES, INDUSTRY_ICONS, STEPS, TALL_BANNERS, WHY,
)


def _banner(key):
    image, headline = BANNERS[key]
    return {"image": image, "headline": headline, "tall": image in TALL_BANNERS}


def _industries():
    return [
        {"name": name, "categories": cats, "icon": INDUSTRY_ICONS.get(name, INDUSTRY_ICONS["Other"])}
        for name, cats in INDUSTRIES.items()
    ]


def home(request):
    return render(request, "core/home.html", {
        "is_home": True,
        "pills": [{"label": l, "text": t, "url": reverse(u)} for l, t, u in HERO_PILLS],
        "intro": _("Access the machines you need. Share the capacity you have. Now, what are we building?"),
        "features": [
            {"img": img, "eyebrow": e, "title": ti, "text": tx, "url": reverse(u), "cta": c, "flip": i % 2 == 1}
            for i, (img, e, ti, tx, u, c) in enumerate(FEATURES)
        ],
        "industries": _industries(),
        "steps": STEPS,
        "why": WHY,
        "faq": FAQ,
    })


def industries(request):
    return render(request, "core/industries.html", {"banner": _banner("industries"), "industries": _industries()})


def how(request):
    return render(request, "core/how.html", {"banner": _banner("how"), "steps": STEPS, "faq": FAQ})


def about(request):
    return render(request, "core/about.html", {"banner": _banner("about"), "why": WHY})


def contact(request):
    return render(request, "core/contact.html", {"banner": _banner("contact")})


# Pages that later phases build. Until then they say which phase brings them.
COMING = {
    "explore": (_("Explore Machines"), 4),
    "login": (_("Login"), 1),
    "register": (_("Create account"), 1),
}


def coming_soon(request, page):
    title, phase = COMING[page]
    return render(request, "core/coming_soon.html", {"banner": _banner(page), "title": title, "phase": phase})


def page_not_found(request, exception=None):
    return render(request, "404.html", status=404)


def server_error(request):
    return render(request, "500.html", status=500)
