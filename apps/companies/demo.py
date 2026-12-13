"""Demo companies from the prototype (fictional), with sample placeholder
documents, so the verification queues have something in them.

Used by `manage.py seed_demo`. Registration and licence numbers are made up.
"""
from datetime import datetime, timedelta

from django.core.files.base import ContentFile
from django.utils import timezone

NOTE = "Fictional company created for the MAKRON demonstration."

# email, manager name, role, company fields, status, submitted, reviewed, admin note
COMPANIES = [
    ("bengal@makron.demo", "Bengal Manager", "provider", {
        "name": "Bengal Precision Works", "industry": "Other", "business_category": "Precision engineering and CNC machining",
        "address": "Plot 21, BSCIC Industrial Estate, Tongi", "division": "Dhaka", "district": "Gazipur", "city": "Tongi",
        "founded": 2009, "specializations": "CNC milling, CNC turning, sheet-metal bending, precision surface grinding",
        "description": "Precision engineering workshop with CNC milling, turning, press-brake and grinding capacity that is idle part of each month.",
        "website": "https://bengal-precision.example"}, "verified", "2026-10-02 10:00", "2026-10-06 15:30", ""),
    ("padmametal@makron.demo", "Padma Metal Manager", "renter", {
        "name": "Padma Metal & Engineering SME", "industry": "Other", "business_category": "Light engineering and metal fabrication",
        "address": "House 8, Road 3, Jinjira, Keraniganj", "division": "Dhaka", "district": "Dhaka", "city": "Keraniganj",
        "founded": 2016, "specializations": "Conveyor parts, brackets, small machine components",
        "description": "Small light-engineering firm that makes conveyor parts and brackets and rents machine time for larger orders.",
        "website": "https://padma-metal.example"}, "verified", "2026-10-12 11:00", "2026-10-15 12:00", ""),
    ("buriganga@makron.demo", "Buriganga Manager", "renter", {
        "name": "Buriganga Switchgear & Fabrication", "industry": "Other", "business_category": "Electrical switchgear and enclosures",
        "address": "Plot 5, Shyampur Industrial Area", "division": "Dhaka", "district": "Dhaka", "city": "Shyampur",
        "founded": 2012, "specializations": "Distribution boards, junction housings, panel enclosures",
        "description": "Builds low-voltage distribution boards and enclosures for local contractors."},
     "verified", "2026-10-20 09:30", "2026-10-23 16:00", ""),
    ("delta@makron.demo", "Delta Manager", "provider", {
        "name": "Delta Polymer Industries", "industry": "Plastics", "business_category": "Plastic injection moulding",
        "address": "Plot 44, BSCIC, Fatullah", "division": "Dhaka", "district": "Narayanganj", "city": "Fatullah",
        "founded": 2011, "specializations": "HDPE and PP moulded housings, crates and caps",
        "description": "Injection moulding plant with spare press hours between seasonal orders."},
     "verified", "2026-09-25 10:00", "2026-09-29 14:00", ""),
    ("metro@makron.demo", "Metro Manager", "provider", {
        "name": "Metro Metal Works", "industry": "Other", "business_category": "Sheet-metal cutting and finishing",
        "address": "12 Tejgaon Industrial Area", "division": "Dhaka", "district": "Dhaka", "city": "Tejgaon",
        "founded": 2007, "specializations": "Fiber laser cutting, powder coating",
        "description": "Sheet-metal job shop in Tejgaon with laser cutting and powder coating lines."},
     "verified", "2026-09-30 10:00", "2026-10-03 10:00", ""),
    ("barind@makron.demo", "Barind Manager", "provider", {
        "name": "Barind Food Equipment Works", "industry": "Food & Agro-processing", "business_category": "Food processing equipment",
        "address": "BSCIC Industrial Estate, Sapura", "division": "Rajshahi", "district": "Rajshahi", "city": "Sapura",
        "founded": 2018, "specializations": "Mango pulping, drying",
        "description": "Applicant: food processing workshop that wants to list a pulping line."},
     "pending", "2026-12-03 10:20", None, ""),
    ("sylhettea@makron.demo", "Sylhet Tea Manager", "renter", {
        "name": "Sylhet Tea Packers", "industry": "Food & Agro-processing", "business_category": "Tea blending and packing",
        "address": "Khadimnagar Road", "division": "Sylhet", "district": "Sylhet", "city": "Sylhet",
        "founded": 2020, "specializations": "Retail tea packs",
        "description": "Applicant: small tea packer that wants to rent packaging capacity in peak season."},
     "pending", "2026-12-04 15:45", None, ""),
    ("jashore@makron.demo", "Jashore Manager", "renter", {
        "name": "Jashore Jute Crafts", "industry": "Garments & Textile", "business_category": "Jute bags and crafts",
        "address": "Noapara Road", "division": "Khulna", "district": "Jashore", "city": "Jashore",
        "founded": 2019, "specializations": "Jute shopping bags, home textiles",
        "description": "Applicant: jute products SME that needs cutting and sewing capacity."},
     "info_requested", "2026-11-29 12:00", "2026-12-01 10:00",
     "Please upload a clearer copy of the trade licence; the licence number is not readable."),
    ("apex@makron.demo", "Apex Manager", "provider", {
        "name": "Apex Textile Solutions", "industry": "Garments & Textile", "business_category": "Garment cutting and finishing",
        "address": "Plot 3, Hemayetpur Road", "division": "Dhaka", "district": "Dhaka", "city": "Savar",
        "founded": 2014, "specializations": "Automated fabric cutting for woven and knit orders",
        "description": "Cutting room service for garment factories around Savar and Ashulia."},
     "verified", "2026-09-28 10:00", "2026-10-01 11:00", ""),
    ("coastal@makron.demo", "Coastal Manager", "provider", {
        "name": "Coastal Packaging Ltd", "industry": "Food & Agro-processing", "business_category": "Contract food packaging",
        "address": "Road 7, BSCIC Kalurghat", "division": "Chattogram", "district": "Chattogram", "city": "Kalurghat",
        "founded": 2013, "specializations": "Flow-wrapping, multipacks, retail packs",
        "description": "Contract packer for snack and biscuit brands in Chattogram."},
     "verified", "2026-10-05 10:00", "2026-10-08 13:00", ""),
]


def _at(text):
    return timezone.make_aware(datetime.strptime(text, "%Y-%m-%d %H:%M")) if text else None


def sample_pdf(title):
    """A one-page PDF that says plainly it is a sample, not a real document."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    lines = [f"SAMPLE DOCUMENT - {title}", "MAKRON demo data. This is not a real certificate.", NOTE]
    stream = "BT /F1 13 Tf 50 780 Td 18 TL " + " ".join(f"({esc(line)}) '" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def seed(stdout=None):
    from apps.accounts.models import User

    from apps.catalog.models import Industry

    from .models import Company, Document, Event

    S = Company.Status
    admin = User.objects.filter(email="admin@makron.demo").first()
    for index, (email, manager, role, fields, status, submitted, reviewed, note) in enumerate(COMPANIES, 1):
        user, made = User.objects.get_or_create(email=email, defaults={"name": manager, "role": role})
        if made:
            user.set_unusable_password()
        user.name, user.role, user.is_demo, user.is_active = manager, role, True, True
        user.phone = user.phone or "01700000000"
        user.email_verified_at = user.email_verified_at or timezone.now()
        user.save()

        industry = Industry.objects.get(name=fields["industry"])
        values = {**fields, "industry": industry, "description": f"{fields['description']} {NOTE}", "contact": manager,
                  "phone": f"0170000{index:04d}", "email": email, "reg_no": f"C-DEMO-{1000 + index}",
                  "license_no": f"TRAD/DEMO/{2000 + index}", "caab_applicable": "no", "status": status,
                  "review_note": note, "submitted_at": _at(submitted), "reviewed_at": _at(reviewed)}
        company, created = Company.objects.update_or_create(user=user, defaults=values)
        if created:
            accepted = status == S.VERIFIED
            for doc_type, label in ((Document.Type.REGISTRATION, "Company registration certificate"),
                                    (Document.Type.TRADE_LICENCE, "Trade licence")):
                data = sample_pdf(f"{label} - {company.name}")
                document = Document(company=company, doc_type=doc_type, original_name=f"sample-{doc_type}.pdf",
                                    content_type="application/pdf", size=len(data),
                                    review=Document.Review.ACCEPTED if accepted else Document.Review.PENDING,
                                    uploaded_at=_at(submitted))
                document.file.save(f"sample-{doc_type}.pdf", ContentFile(data), save=True)
            Event.objects.create(company=company, status=S.UNVERIFIED, actor=user, note="Company profile created",
                                 at=_at(submitted) - timedelta(days=1))
            Event.objects.create(company=company, status=S.PENDING, actor=user, note="Submitted for verification",
                                 at=_at(submitted))
            if reviewed:
                Event.objects.create(company=company, status=S.UNDER_REVIEW, actor=admin, at=_at(reviewed) - timedelta(hours=3))
                Event.objects.create(company=company, status=status, actor=admin, at=_at(reviewed), note=note,
                                     checks="identity,registration,address,contact" if status == S.VERIFIED else "")
        if stdout:
            stdout.write(f"{'Created' if created else 'Updated'} company  {company.name} ({company.get_status_display()})")
