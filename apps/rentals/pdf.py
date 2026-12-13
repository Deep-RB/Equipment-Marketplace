"""The rental agreement and payment receipts as PDFs, written by hand like the
prototype's (no library). English only: the standard PDF fonts have no Bangla letters, so any
character they cannot show is replaced with "?"."""
import textwrap

from django.conf import settings
from django.utils.timezone import localtime

from .models import Rental

PAGE_W, PAGE_H, MARGIN, LINE = 595, 842, 50, 14
WRAP = 92  # characters per line at 10 pt Helvetica in the text width


def bdt(paisa):
    if paisa is None:
        return "-"
    taka, rest = divmod(int(paisa), 100)
    return f"BDT {taka:,}" + (f".{rest:02d}" if rest else "")


def _esc(text):
    text = str(text).encode("latin-1", "replace").decode("latin-1")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _lines(rows):
    """rows: (label, value) pairs, or (heading,) alone. Yields (font, size, text)."""
    for row in rows:
        if len(row) == 1:
            yield ("F2", 12, ""), ("F2", 12, row[0])
            continue
        label, value = row
        wrapped = textwrap.wrap(f"{label}: {value if value not in (None, '') else '-'}", WRAP) or [""]
        for i, part in enumerate(wrapped):
            yield (("F1", 10, ("    " if i else "") + part),)


def document(title, subtitle, rows):
    pages, current, y = [], [], PAGE_H - MARGIN
    header = [("F2", 16, title), ("F1", 9, subtitle), ("F1", 10, "")]
    flat = [line for group in _lines(rows) for line in (group if isinstance(group[0], tuple) else [group])]
    for font, size, text in header + flat:
        if y < MARGIN + LINE:
            pages.append(current)
            current, y = [], PAGE_H - MARGIN
        current.append(f"BT /{font} {size} Tf {MARGIN} {y} Td ({_esc(text)}) Tj ET")
        y -= LINE + (4 if size > 10 else 0)
    pages.append(current)

    objects = ["<< /Type /Catalog /Pages 2 0 R >>", None,
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
    kids = []
    for n, page in enumerate(pages, 1):
        footer = f"BT /F1 8 Tf {MARGIN} 30 Td ({_esc(f'{settings.SITE_NAME} - page {n} of {len(pages)}')}) Tj ET"
        stream = "\n".join(page + [footer])
        objects.append(f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream")
        content = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                       f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content} 0 R >>")
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"

    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


PAYMENT_TEXT = {
    "offsite": "100% of the agreed rental charge before collecting the machine",
    "onsite": "40% advance before usage, remaining 60% after the work is finished",
}


def payment_rows(t):
    if t.get("kind") == "partnership":
        model = "Revenue share" if t["share_model"] == "revenue" else "Profit share"
        return [("Method", t["payment_method"]), ("Proposal", t["proposal"]),
                ("Provider share", f"{t['share_pct']}% ({model})"), ("Calculation method", t["profit_method"]),
                ("Payment date", t["payment_date"]), ("Advance", bdt(t["advance"])), ("Reporting", t["reporting"]),
                ("Estimated provider share", f"{bdt(t['estimate_share'])} (estimate from the proposal)")]
    return [("Method", PAYMENT_TEXT.get(t["mode"])), ("Rental charge", bdt(t["total"])),
            ("Before start", bdt(t["advance"])), ("After the work", bdt(t["remaining"]))]


def agreement(rental, agreement):
    t = agreement.terms

    def company(c):
        return [("Name", c["name"]), ("Address", f"{c['address']}, {c['district']}"), ("Contact person", c["contact"]),
                ("Phone", c["phone"]), ("Registration number", c["reg_no"]), ("Trade licence", c["license_no"])]

    demo = " Demonstration document; not legal advice." if settings.DEMO_MODE else ""
    rows = [("Provider",), *company(t["provider"]), ("Renter",), *company(t["renter"]),
            ("Rental",), ("Machine", t["machine"]), ("Machine ID", t["machine_id"]),
            ("Period", f"{t['start']} to {t['end']} ({t['days']} days)"),
            ("Usage", "At the provider's factory" if t["mode"] == Rental.Mode.ONSITE else "At the renter's factory"),
            ("Location", t["location"]),
            ("Payment",), *payment_rows(t),
            ("Responsibilities and conditions",), ("Transportation", t["transport"]), ("Operator", t["operator"]),
            ("Maintenance", t["maintenance"]), ("Damage", t["damage"]), ("Return", t["return"]),
            ("Cancellation", t["cancellation"]), ("Additional", t["additional"]),
            ("Acceptance",),
            ("Provider accepted", localtime(agreement.provider_at).strftime("%d %b %Y %H:%M") if agreement.provider_at else "Not yet"),
            ("Renter accepted", localtime(agreement.renter_at).strftime("%d %b %Y %H:%M") if agreement.renter_at else "Not yet")]
    title = "Production Partnership Agreement" if t.get("kind") == "partnership" else "Machine Rental Agreement"
    return document(title, f"{rental.code}, version {agreement.version}.{demo}", rows)


def receipt(payment):
    """A receipt for a paid payment (the prototype's DEMO PAYMENT RECEIPT). A
    demo payment says no money moved; a payment the provider confirmed says
    MAKRON recorded it but did not handle the money."""
    rental = payment.rental
    demo = settings.DEMO_MODE or payment.recorded_by_id == rental.renter.user_id
    if demo:
        title, subtitle = "DEMO PAYMENT RECEIPT", "DEMO PAYMENT - No real money was charged."
    else:
        title, subtitle = "PAYMENT RECEIPT", "Paid outside MAKRON and confirmed by the provider. MAKRON did not handle the money."
    kind = {"advance": "Advance", "full": "Full payment", "remaining": "Remaining balance",
            "share": "Owner's share"}.get(payment.kind, payment.kind)
    rows = [("Payment",), ("Receipt number", payment.code), ("Transaction reference", payment.reference or "-"),
            ("Amount", bdt(payment.amount)), ("Type", kind),
            ("Method", payment.method + (" (simulated)" if demo else "")),
            ("Date", localtime(payment.paid_at).strftime("%d %b %Y %H:%M")),
            ("Rental",), ("Request", rental.code), ("Machine", rental.machine.name),
            ("Period", f"{rental.start:%Y-%m-%d} to {rental.end:%Y-%m-%d}"),
            ("Payer", rental.renter.name), ("Payee", rental.provider.name)]
    return document(title, subtitle, rows)
