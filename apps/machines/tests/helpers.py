from datetime import date

from apps.accounts.models import User
from apps.accounts.tests.helpers import make_user
from apps.catalog.models import Category
from apps.companies.models import Company
from apps.machines.models import Machine

FIELDS = {
    "brand": "Haas", "model_no": "VF-2", "year": 2019, "location": "Gazipur",
    "description": "Vertical machining centre.", "capacity": 40, "capacity_unit": "parts/shift",
    "condition": "good", "mode": "onsite", "availability": "available",
    "fixed_on": True, "rate": 1_500_000, "rate_unit": "day", "partner_on": False,
}


def provider(email="owner@example.com", status=Company.Status.VERIFIED, name="Owner Works", **extra):
    user = make_user(User.Role.PROVIDER, email=email)
    fields = {"district": "Gazipur", "city": "Tongi", "division": "Dhaka"} | extra
    company = Company.objects.create(
        user=user, name=name, reg_no=f"REG-{user.pk}", status=status, industry_id=category().industry_id,
        caab_applicable="no", address="Road 1", contact=user.name, phone="01712345678", email=user.email, **fields)
    return company


def category(name="CNC Machining", industry=None):
    found = Category.objects.filter(name=name)
    return (found.filter(industry__name=industry) if industry else found).get()


def machine(company, name="CNC Mill", status=Machine.Status.APPROVED, **extra):
    fields = {**FIELDS, "category": extra.pop("category", None) or category()} | extra
    return Machine.objects.create(company=company, name=name, status=status, **fields)


def form_data(**extra):
    """POST data for the listing form."""
    data = {
        "name": "Laser Cutter", "category": category("Laser Cutting").pk, "brand": "Bodor", "model_no": "P3015",
        "year": "2021", "location": "Tongi", "description": "Fibre laser for sheet metal.", "function": "Cutting",
        "capacity": "120", "capacity_unit": "sheets/shift", "capacity_text": "", "condition": "excellent",
        "last_service": "", "power": "", "operator": "", "safety": "", "inspection": "", "specs": "",
        "requirements": "", "fixed_on": "on", "rate": "2800", "rate_unit": "day", "share_model": "",
        "share_pct": "", "min_days": "1", "max_days": "30", "availability": "available", "mode": "onsite",
        "stock_photo": "laser-cutting-machine", "purchase_date": "", "price": "", "salvage": "", "life_years": "",
        "t_operator": "", "t_transport": "", "t_maintenance": "", "t_damage": "", "t_return": "",
    }
    data.update({k: v for k, v in extra.items() if v is not None})
    for key in [k for k, v in extra.items() if v is None]:
        data.pop(key, None)
    return data


def today():
    from django.utils import timezone
    return timezone.localdate()


def day(text):
    return date.fromisoformat(text)
