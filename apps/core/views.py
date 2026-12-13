from django.db.models import Prefetch
from django.shortcuts import render
from django.urls import reverse

from apps.catalog.models import Category, Industry
from apps.core.i18n import localized
from apps.content.models import Faq, Feature, HeroPill, PageBanner, Reason, Step


def banner_for(key):
    """The banner of a public page, as the administrator set it in the panel."""
    banner = PageBanner.objects.filter(page=key).first()
    if banner is None:
        return None
    return {"image": banner.image_url, "headline": localized(banner, "headline"), "tall": banner.tall}


def _industries():
    """Industries shown on the site, each with its shown categories."""
    shown = Category.objects.filter(is_active=True).order_by("order", "name")
    return Industry.objects.filter(is_active=True).prefetch_related(Prefetch("categories", queryset=shown))


def link(spec):
    """'app:name' or 'app:name?query' -> URL."""
    name, _sep, query = spec.partition("?")
    return reverse(name) + (f"?{query}" if query else "")


def _shown(model):
    return model.objects.filter(is_active=True)


def home(request):
    from apps.machines.market import home_machines  # the marketplace imports this module

    industries = list(_industries())
    return render(request, "core/home.html", {
        "is_home": True,
        "pills": _shown(HeroPill),
        "features": _shown(Feature),
        "industries": industries,
        "machines": home_machines(),
        "steps": _shown(Step),
        "why": _shown(Reason),
        "faq": _shown(Faq),
    })


def industries(request):
    return render(request, "core/industries.html", {"banner": banner_for("industries"), "industries": _industries()})


def how(request):
    return render(request, "core/how.html", {"banner": banner_for("how"), "steps": _shown(Step), "faq": _shown(Faq)})


def about(request):
    return render(request, "core/about.html", {"banner": banner_for("about"), "why": _shown(Reason)})


def contact(request):
    return render(request, "core/contact.html", {"banner": banner_for("contact")})


def page_not_found(request, exception=None):
    return render(request, "404.html", status=404)


def server_error(request):
    return render(request, "500.html", status=500)
