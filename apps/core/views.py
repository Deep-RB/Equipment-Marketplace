from django.core.cache import cache
from django.db import connection
from django.db.models import Prefetch
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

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
    from apps.analytics.stats import impact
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
        "impact": impact(),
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


def permission_denied(request, exception=None):
    return render(request, "403.html", status=403)


def bad_request(request, exception=None):
    return render(request, "400.html", status=400)


def server_error(request):
    # 500.html stands alone (no database, no context processors): it must render when they fail.
    return render(request, "500.html", status=500)


def csrf_failure(request, reason=""):
    """A form sent without a valid security token: usually a page left open for a long time,
    or cookies blocked. Explain it and offer the way back instead of Django's technical page."""
    back = request.META.get("HTTP_REFERER", "")
    if not url_has_allowed_host_and_scheme(back, {request.get_host()}, request.is_secure()):
        back = ""
    return render(request, "403_csrf.html", {"back": back}, status=403)


@require_GET
def robots_txt(request):
    lines = ["User-agent: *"]
    lines += [f"Disallow: {path}" for path in ROBOTS_DISALLOW]
    lines += ["", f"Sitemap: {request.build_absolute_uri(reverse('core:sitemap'))}"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


# Workspaces, account and form pages: nothing for a search engine there.
ROBOTS_DISALLOW = ["/admin/", "/owner/", "/sme/", "/account/", "/login/", "/logout/", "/password-reset/",
                   "/requests/", "/proposals/", "/rentals/", "/payments/", "/reviews/", "/disputes/",
                   "/documents/", "/notifications/", "/assistant/", "/i18n/", "/django-admin/", "/demo-login/",
                   "/health/", "/machines/*/rent/", "/machines/*/propose/", "/machines/*/save/"]


def favicon(request):
    # Looked up per request: the hashed file name only exists once collectstatic has run.
    return HttpResponseRedirect(static("img/icon-192.png"))


@never_cache
@require_GET
def health(request):
    """For uptime monitors and the deploy script: 200 when the database and cache answer, else 503."""
    checks = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception:                     # the monitor needs an answer, not a traceback
        checks["database"] = "error"
    try:
        cache.set("health-check", "ok", 10)
        checks["cache"] = "ok" if cache.get("health-check") == "ok" else "error"
    except Exception:
        checks["cache"] = "error"
    healthy = all(value == "ok" for value in checks.values())
    return JsonResponse({"status": "ok" if healthy else "error", **checks}, status=200 if healthy else 503)
