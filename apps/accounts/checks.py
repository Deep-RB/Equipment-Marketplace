from django.conf import settings
from django.core.checks import Warning, register


@register()
def demo_mode_check(app_configs, **kwargs):
    if getattr(settings, "DEMO_MODE", False) and not settings.DEBUG:
        return [Warning(
            "DEMO_MODE is on while DEBUG is off.",
            hint="Anyone can sign in as the demo provider, renter and administrator with one tap. "
                 "Turn DEMO_MODE off on a real site.",
            id="accounts.W001",
        )]
    return []
