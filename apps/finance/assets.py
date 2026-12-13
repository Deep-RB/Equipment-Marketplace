"""Machine depreciation, the rental price suggestion and earnings, worked out
as the prototype does (makron/web/src/demo/server.ts: depreciation, asset,
price-suggestion and analytics). Amounts are paisa."""
import math
from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.machines.models import MaintenanceRecord
from apps.partnerships.models import share_of
from apps.rentals.models import Payment


def months_between(start, end):
    """Whole months from start to end (0 when end is earlier)."""
    months = (end.year - start.year) * 12 + end.month - start.month
    if end.day < start.day:
        months -= 1
    return max(months, 0)


def depreciation(cost, salvage, life_years, bought, at=None):
    """Straight-line depreciation. None when the figures do not allow it."""
    at = at or timezone.localdate()
    life = Decimal(life_years)
    life_months = int(life * 12)
    if not (cost and cost > 0) or life_months <= 0 or salvage is None or not 0 <= salvage <= cost:
        return None
    base = cost - salvage
    age = months_between(bought, at)
    used = min(age, life_months)
    accumulated = base * used // life_months
    history = []
    for year in range(math.ceil(life) + 1):
        months = min(year * 12, life_months)
        book = cost - base * months // life_months
        history.append({"year": bought.year + year, "book": book, "past": months <= age,
                        "width": round(100 * book / cost, 1)})
    return {"cost": cost, "salvage": salvage, "life_years": life, "annual": (base * 12 + life_months // 2) // life_months,
            "monthly": (base + life_months // 2) // life_months, "accumulated": accumulated,
            "book_value": cost - accumulated, "age_months": age, "remaining_months": life_months - used,
            "age": divmod(age, 12), "remaining": divmod(life_months - used, 12), "history": history}


def asset(machine, at=None):
    """The depreciation of one machine plus its maintenance spending, or None
    when its asset details (price, purchase date, useful life) are missing."""
    if not (machine.price and machine.purchase_date and machine.life_years):
        return None
    at = at or timezone.localdate()
    figures = depreciation(machine.price, machine.salvage or 0, machine.life_years, machine.purchase_date, at)
    if figures is None:
        return None
    log = MaintenanceRecord.objects.filter(machine=machine)
    figures["maintenance_total"] = log.aggregate(total=Sum("cost"))["total"] or 0
    figures["maintenance_year"] = log.filter(date__gte=at - timedelta(days=365)).aggregate(
        total=Sum("cost"))["total"] or 0
    return figures


def suggest(annual_dep, annual_maint, rental_days, power_day, operator_day, margin):
    """A daily rate that covers depreciation, maintenance and running costs,
    plus the margin. An estimate only: the owner sets the listing price."""
    base = (annual_dep + annual_maint) // rental_days + power_day + operator_day
    daily = base + share_of(base, margin)
    return {"daily": daily, "hourly": daily // 8, "monthly": daily * 26}


def month_starts(start, end):
    day = start.replace(day=1)
    while day <= end:
        yield day
        day = (day.replace(day=28) + timedelta(days=4)).replace(day=1)


def earnings(company, start, end):
    """Money the provider received from start to end (local dates), by month,
    and what its machines' maintenance cost in the same period."""
    paid = Payment.objects.filter(rental__provider=company, state=Payment.State.PAID,
                                  paid_at__date__gte=start, paid_at__date__lte=end)
    by_month = {row["month"].date() if hasattr(row["month"], "date") else row["month"]: row["total"]
                for row in paid.annotate(month=TruncMonth("paid_at")).values("month").annotate(total=Sum("amount"))}
    monthly = [{"month": month, "value": by_month.get(month, 0)} for month in month_starts(start, end)]
    top = max((m["value"] for m in monthly), default=0) or 1
    for m in monthly:
        m["width"] = round(100 * m["value"] / top, 1)
    maintenance = MaintenanceRecord.objects.filter(machine__company=company, date__gte=start, date__lte=end) \
        .aggregate(total=Sum("cost"))["total"] or 0
    return {"start": start, "end": end, "earnings": sum(m["value"] for m in monthly), "monthly": monthly,
            "maintenance": maintenance, "count": paid.count()}
