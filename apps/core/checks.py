"""`manage.py check --deploy`: MAKRON settings that are fine on a laptop but wrong on a live site."""
from pathlib import Path

from django.conf import settings
from django.core.checks import Error, Tags, Warning, register

CONSOLE_EMAIL = {"django.core.mail.backends.console.EmailBackend", "django.core.mail.backends.locmem.EmailBackend",
                 "django.core.mail.backends.dummy.EmailBackend", "django.core.mail.backends.filebased.EmailBackend"}


def _inside(child, parent):
    try:
        Path(child).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


@register(Tags.security, deploy=True)
def production_settings(app_configs, **kwargs):
    found = []
    if settings.CACHES["default"]["BACKEND"].endswith("LocMemCache"):
        found.append(Warning(
            "The cache is local to each web worker (CACHE_BACKEND=locmem).",
            hint="Login and rate limits are counted per worker, so they are weaker than intended. "
                 "Use CACHE_BACKEND=db (then run `manage.py createcachetable`), file or redis.",
            id="makron.W001"))
    if settings.EMAIL_BACKEND in CONSOLE_EMAIL:
        found.append(Warning(
            "Emails are not sent (the %s email backend)." % settings.EMAIL_BACKEND.split(".")[-2],
            hint="Verification codes, password resets and notifications would never arrive. Set EMAIL_HOST and friends.",
            id="makron.W002"))
    if not settings.HTTPS_ONLY:
        found.append(Warning(
            "HTTPS_ONLY is off.",
            hint="Behind HTTPS set HTTPS_ONLY=1: it redirects to HTTPS, secures the cookies and sends HSTS.",
            id="makron.W003"))
    if settings.SMS_BACKEND == "console":
        found.append(Warning(
            "SMS_BACKEND=console writes phone verification codes to the server log.",
            hint="Leave SMS_BACKEND empty (phone verification off) until an SMS gateway is set up.",
            id="makron.W004"))
    if settings.CONTACT_EMAIL.endswith(".demo"):
        found.append(Warning(
            "CONTACT_EMAIL is still the demo address (%s)." % settings.CONTACT_EMAIL,
            hint="Set CONTACT_EMAIL to the real support address; it is shown on the site and sends the emails.",
            id="makron.W005"))
    if not settings.ADMINS:
        found.append(Warning(
            "ADMINS is empty, so nobody is emailed when a page fails.",
            hint='Set ADMINS="Name <email>" in the environment.',
            id="makron.W006"))
    for name in ("STATIC_ROOT", "MEDIA_ROOT"):
        if _inside(settings.PRIVATE_MEDIA_ROOT, getattr(settings, name)):
            found.append(Error(
                "PRIVATE_MEDIA_ROOT is inside %s, so company documents could be downloaded by anyone." % name,
                hint="Keep PRIVATE_MEDIA_ROOT outside every folder the web server publishes.",
                id="makron.E001"))
    return found
