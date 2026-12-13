from django.apps import AppConfig


class PanelConfig(AppConfig):
    """MAKRON's own admin panel pages (the /admin/ workspace)."""

    name = "apps.panel"
    label = "panel"
    verbose_name = "Admin panel"
