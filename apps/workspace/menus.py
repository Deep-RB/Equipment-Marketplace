"""Side menus of the three workspaces, as in the prototype.

Each item is (section, label, phase). phase is None when the section is built;
otherwise the section shows a "coming in Phase N" page until that phase lands.
"""
from dataclasses import dataclass, field

from django.utils.translation import gettext_lazy as _

from apps.accounts.models import User


@dataclass(frozen=True)
class Item:
    section: str
    label: str
    phase: int | None = None


@dataclass(frozen=True)
class Workspace:
    space: str
    role: str
    nav: list = field(default_factory=list)
    more: list = field(default_factory=list)

    def items(self):
        return [*self.nav, *self.more]

    def find(self, section):
        return next((item for item in self.items() if item.section == section), None)


OWNER = Workspace("owner", User.Role.PROVIDER, nav=[
    Item("overview", _("Overview")),
    Item("equipment", _("My Equipment"), 3),
    Item("add-equipment", _("Add Equipment"), 3),
    Item("requests", _("Rental Requests"), 5),
    Item("proposals", _("Partnership Proposals"), 6),
    Item("utilization", _("Asset Utilization"), 8),
    Item("company-profile", _("Company Profile")),
    Item("settings", _("Settings")),
], more=[
    Item("active", _("Active Rentals"), 5),
    Item("agreements", _("Agreements"), 7),
    Item("payments", _("Payments"), 7),
    Item("earnings", _("Earnings"), 7),
    Item("depreciation", _("Machine Depreciation"), 7),
    Item("maintenance", _("Maintenance History"), 3),
    Item("analytics", _("Analytics"), 8),
    Item("notifications", _("Notifications"), 9),
    Item("reviews", _("Reviews"), 9),
])

SME = Workspace("sme", User.Role.RENTER, nav=[
    Item("overview", _("Overview")),
    Item("explore", _("Explore Equipment"), 4),
    Item("saved", _("Saved Equipment"), 4),
    Item("requests", _("My Requests"), 5),
    Item("proposals", _("Partnership Proposals"), 6),
    Item("profile", _("Profile")),
    Item("settings", _("Settings")),
], more=[
    Item("active", _("Active Rentals"), 5),
    Item("agreements", _("Agreements"), 7),
    Item("payments", _("Payments"), 7),
    Item("notifications", _("Notifications"), 9),
    Item("reviews", _("Reviews"), 9),
])

ADMIN = Workspace("admin", User.Role.ADMIN, nav=[
    Item("overview", _("Overview")),
    Item("providers", _("Provider Verification")),
    Item("renters", _("Renter Verification")),
    Item("companies", _("All companies")),
    Item("users", _("Users")),
    Item("categories", _("Industries & categories")),
    Item("content", _("Site content")),
    Item("platform", _("Platform settings")),
    Item("settings", _("My account")),
], more=[
    Item("analytics", _("Platform Analytics"), 8),
    Item("machines", _("Machine Listings"), 3),
    Item("requests", _("Rental Requests"), 5),
    Item("agreements", _("Agreements"), 7),
    Item("payments", _("Payments"), 7),
    Item("reviews", _("Reviews"), 9),
    Item("chat", _("Chat Assistant"), 9),
    Item("disputes", _("Disputes"), 9),
])

WORKSPACES = {w.space: w for w in (OWNER, SME, ADMIN)}
