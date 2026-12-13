"""The one-tap demo accounts (the same addresses the prototype uses)."""
from django.utils.translation import gettext_lazy as _

# role -> (email, person name, label on the login button, who it is)
DEMO_ACCOUNTS = {
    "provider": ("bengal@makron.demo", "Bengal Manager", _("Provider Demo"), _("Bengal Precision Works")),
    "renter": ("padmametal@makron.demo", "Padma Metal Manager", _("Renter Demo"), _("Padma Metal & Engineering SME")),
    "admin": ("admin@makron.demo", "Platform Administrator", _("Admin Demo"), _("Platform Administrator")),
}
