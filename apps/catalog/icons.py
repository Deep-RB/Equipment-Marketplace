"""Line-art industry icons (SVG path data in a 64x64 box). An administrator
picks one of these for each industry."""
from django.utils.translation import gettext_lazy as _

ICONS = {
    "textile": (_("Fabric"), "M12 40c10-20 30 20 40 0M12 28c10-20 30 20 40 0M12 52c10-20 30 20 40 0"),
    "steel": (_("Rolling mill"), "M10 22h44M10 42h44M22 22a10 10 0 100 20M42 22a10 10 0 100 20"),
    "cement": (_("Silo"), "M16 52h32l-4-26H20zM24 26l4-12h8l4 12"),
    "pharma": (_("Capsule"), "M20 44l24-24a8.5 8.5 0 0112 12L32 56a8.5 8.5 0 01-12-12zM30 34l12 12"),
    "food": (_("Grain"), "M32 56V20M32 32c-14 0-16-12-16-16 12 0 16 8 16 16zm0 12c14 0 16-12 16-16-12 0-16 8-16 16z"),
    "paper": (_("Paper"), "M18 10h20l10 10v34H18zM38 10v10h10M25 32h16M25 42h16"),
    "construction": (_("Crane"), "M10 54h44M18 54V14h6v40M24 18h28M24 14l28 4M46 18v12M42 30h8v8h-8z"),
    "plastics": (_("Bottle"), "M26 10h12v8l6 8v28H20V26l6-8zM20 36h24"),
    "general": (_("Gear"), "M32 20a12 12 0 100 24 12 12 0 000-24zM32 8v8M32 48v8M8 32h8M48 32h8M15 15l6 6M43 43l6 6M49 15l-6 6M21 43l-6 6"),
}

ICON_CHOICES = [(key, label) for key, (label, _path) in ICONS.items()]


def icon_path(key):
    return ICONS.get(key, ICONS["general"])[1]
