"""Fixed site content for the public pages.

Industries and categories live here only until Phase 3, when they move into the
database (catalog app) with the same names. All text is the English key used by
the translation catalog (locale/bn.txt), so keep the wording identical.
"""
from django.utils.translation import gettext_lazy as _

# Industry -> categories, as in the prototype's seed data.
INDUSTRIES = {
    "Garments & Textile": ["Industrial Sewing", "Knitting", "Fabric Cutting", "Embroidery", "Dyeing", "Printing"],
    "Steel & Re-rolling (Rod)": ["Rolling Machines", "Metal Cutting", "Metal Processing"],
    "Cement": ["Grinding", "Mixing", "Packaging"],
    "Pharmaceuticals": ["Tablet Processing", "Capsule Processing", "Liquid Processing", "Packaging"],
    "Food & Agro-processing": ["Food Processing", "Sorting", "Drying", "Packaging"],
    "Pulp & Paper": ["Paper Production", "Paper Cutting", "Paper Rolling"],
    "Plastics": ["Injection Molding", "Extrusion", "Blow Molding"],
    "Construction": ["Concrete Mixing", "Earthmoving", "Lifting", "Compaction"],
    "Other": ["General Machinery"],
}

# Line-art icon per industry (SVG path data, 64x64 box).
INDUSTRY_ICONS = {
    "Garments & Textile": "M12 40c10-20 30 20 40 0M12 28c10-20 30 20 40 0M12 52c10-20 30 20 40 0",
    "Steel & Re-rolling (Rod)": "M10 22h44M10 42h44M22 22a10 10 0 100 20M42 22a10 10 0 100 20",
    "Cement": "M16 52h32l-4-26H20zM24 26l4-12h8l4 12",
    "Pharmaceuticals": "M20 44l24-24a8.5 8.5 0 0112 12L32 56a8.5 8.5 0 01-12-12zM30 34l12 12",
    "Food & Agro-processing": "M32 56V20M32 32c-14 0-16-12-16-16 12 0 16 8 16 16zm0 12c14 0 16-12 16-16-12 0-16 8-16 16z",
    "Pulp & Paper": "M18 10h20l10 10v34H18zM38 10v10h10M25 32h16M25 42h16",
    "Construction": "M10 54h44M18 54V14h6v40M24 18h28M24 14l28 4M46 18v12M42 30h8v8h-8z",
    "Plastics": "M26 10h12v8l6 8v28H20V26l6-8zM20 36h24",
    "Other": "M32 20a12 12 0 100 24 12 12 0 000-24zM32 8v8M32 48v8M8 32h8M48 32h8M15 15l6 6M43 43l6 6M49 15l-6 6M21 43l-6 6",
}

STEPS = [
    (_("List or search"), _("Providers list idle machines. Renters search by industry, place, price and dates.")),
    (_("Request and negotiate"), _("Send a request, agree on price and dates, and clarify details in messages.")),
    (_("Agree, then pay"), _("Both parties accept the same agreement version before any payment opens.")),
    (_("Produce and review"), _("Use the machine, complete the rental and review each other.")),
]

WHY = [
    (_("Access without purchase"), _("Pay for the time you need instead of buying costly equipment.")),
    (_("Earn from idle capacity"), _("Turn unused machine hours into rental income.")),
    (_("Clear agreements"), _("Responsibilities, payment terms and versions are recorded.")),
    (_("Company verification"), _("Administrators review trade documents before marking a company verified.")),
]

FAQ = [
    (_("Who pays on MAKRON?"), _("The renter pays the rental charge to use a provider's machine.")),
    (
        _("How are fixed-rent payments split?"),
        _(
            "At the provider's factory: 40% advance and 60% after the work. At the renter's factory: 100% of "
            "the rental charge before collection. It is never the purchase price of the machine."
        ),
    ),
    (
        _("How does profit share work?"),
        _(
            "The percentage, calculation method, payment date, advance and reporting are agreed first. "
            "The 40% and 100% rules do not apply."
        ),
    ),
]

# Home page feature rows: image, eyebrow, title, text, url name, call to action.
FEATURES = [
    ("dual", _("For machine providers"), _("Turn spare capacity into income"),
     _("List a machine, set hourly, daily or monthly rent or a profit share, and keep control of your calendar."),
     "accounts:register?role=provider", _("List Your Machine")),
    ("dog", _("For machine renters"), _("Produce without buying the machine"),
     _("Search verified providers, compare terms and pay only the agreed rental charge."),
     "core:explore", _("Explore Machines")),
    ("cnc", _("Provider asset tools"), _("Know what your machine is worth on paper"),
     _("Straight-line depreciation, maintenance history and an optional rental price estimate. "
       "Book value is not market value."),
     "accounts:register?role=provider", _("Get Started")),
]

# Hero pills: label, the sentence typed when chosen, url name.
HERO_PILLS = [
    (_("Explore machines"), _("Browse idle industrial machines by industry, location, price and dates."), "core:explore"),
    (_("List your machine"), _("Own a machine with spare capacity? List it, set your terms and start earning."), "accounts:register?role=provider"),
    (_("See how we operate"), _("Request, negotiate, agree, then pay. Both parties accept the same agreement first."), "core:how"),
]

# Page banners: image and headline shown under the navigation bar.
BANNERS = {
    "explore": ("gantry", _("Find the machine your next order needs")),
    "industries": ("fleet", _("Capacity across every industry")),
    "how": ("dual", _("From request to finished production")),
    "about": ("dog", _("Shared Power. Greater Possibilities.")),
    "contact": ("rover", _("Let's talk production")),
    "login": ("dual", _("Welcome back")),
    "register": ("dog", _("Join the shared factory network")),
}
TALL_BANNERS = {"dual", "dog", "cnc"}
