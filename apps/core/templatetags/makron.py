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


def group_digits(whole):
    """1234567 -> "12,34,567": Bangladesh groups thousands, then lakhs and crores."""
    text = str(whole)
    if len(text) <= 3:
        return text
    head, tail = text[:-3], text[-3:]
    pairs = []
    while len(head) > 2:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head, *pairs, tail]) if head else ",".join([*pairs, tail])


@register.filter
def money(paisa):
    """Amounts are stored in paisa: {{ 450000|money }} -> ৳4,500 (Bangla digits on Bangla pages)."""
    if paisa is None or paisa == "":
        return "—"
    paisa = int(paisa)
    sign = "-" if paisa < 0 else ""
    whole, cents = divmod(abs(paisa), 100)
    text = f"{sign}৳{group_digits(whole)}" + (f".{cents:02d}" if cents else "")
    return num(text)
