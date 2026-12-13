from django import template
from django.utils.translation import get_language

register = template.Library()

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


@register.filter
def num(value):
    """Show a number with Bangla digits when the page is in Bangla."""
    text = str(value)
    if (get_language() or "").startswith("bn"):
        return text.translate(BN_DIGITS)
    return text


@register.filter
def lookup(mapping, key):
    """{{ counts|lookup:item.section }}: a dictionary value by a variable key."""
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def tr(obj, field):
    """{{ faq|tr:"question" }}: the Bangla text on Bangla pages when there is one."""
    from apps.core.i18n import localized

    return localized(obj, field)
