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
    Item("equipment", _("My Equipment")),
    Item("add-equipment", _("Add Equipment")),
    Item("requests", _("Rental Requests")),
    Item("proposals", _("Partnership Proposals")),
    Item("utilization", _("Asset Utilization")),
    Item("company-profile", _("Company Profile")),
    Item("settings", _("Settings")),
], more=[
    Item("active", _("Active Rentals")),
    Item("agreements", _("Agreements")),
    Item("payments", _("Payments")),
    Item("earnings", _("Earnings")),
    Item("depreciation", _("Machine Depreciation")),
    Item("maintenance", _("Maintenance History")),
    Item("analytics", _("Analytics")),
    Item("notifications", _("Notifications")),
    Item("reviews", _("Reviews")),
])

SME = Workspace("sme", User.Role.RENTER, nav=[
    Item("overview", _("Overview")),
    Item("explore", _("Explore Equipment")),
    Item("saved", _("Saved Equipment")),
    Item("requests", _("My Requests")),
    Item("proposals", _("Partnership Proposals")),
    Item("profile", _("Profile")),
    Item("settings", _("Settings")),
], more=[
    Item("active", _("Active Rentals")),
    Item("agreements", _("Agreements")),
    Item("payments", _("Payments")),
    Item("notifications", _("Notifications")),
    Item("reviews", _("Reviews")),
])

# The prototype's admin menu (makron/web/src/admin.tsx: ADMIN_NAV and MORE).
# Site content is MAKRON's own addition; the prototype has no such screen.
ADMIN = Workspace("admin", User.Role.ADMIN, nav=[
    Item("overview", _("Overview")),
    Item("providers", _("Provider Verification")),
    Item("renters", _("Renter Verification")),
    Item("settings", _("Settings")),
], more=[
    Item("analytics", _("Platform Analytics")),
    Item("companies", _("All companies")),
    Item("users", _("Users")),
    Item("machines", _("Machine Listings")),
    Item("categories", _("Categories")),
    Item("requests", _("Rental Requests")),
    Item("agreements", _("Agreements")),
    Item("payments", _("Payments")),
    Item("reviews", _("Reviews")),
    Item("chat", _("Chat Assistant")),
    Item("disputes", _("Disputes")),
    Item("notifications", _("Notifications")),   # MAKRON's own: the prototype counts them but has no page
    Item("content", _("Site content")),
])

WORKSPACES = {w.space: w for w in (OWNER, SME, ADMIN)}
