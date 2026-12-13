"""Bangladesh mobile numbers, stored in one form: 01XXXXXXXXX (11 digits)."""
import re

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

MOBILE = re.compile(r"01[3-9]\d{8}")


def normalize_bd_mobile(value):
    """Accept 01712345678, +8801712345678, 8801712345678, spaces or dashes; return 01712345678."""
    digits = re.sub(r"[\s\-().]", "", str(value or ""))
    if digits.startswith("+880"):
        digits = "0" + digits[4:]
    elif digits.startswith("880"):
        digits = "0" + digits[3:]
    if not MOBILE.fullmatch(digits):
        raise ValidationError(_("Enter a Bangladesh mobile number, for example 01712345678."), code="phone")
    return digits
