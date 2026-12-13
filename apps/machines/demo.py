"""Demo machines (fictional listings from the prototype) for `manage.py seed_demo`.

Pictures are the bundled Wikimedia Commons photos; listings without one show
their industry's drawing. Blocked dates are placed a few days from today so the
calendars have something to show."""
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

from django.utils import timezone

MAINTENANCE = {
    "CNC Milling Machine (3-Axis VMC)": [(-22, "Spindle bearing check and coolant change", 850000)],
    "Hydraulic CNC Press Brake (160-Ton)": [(-35, "Hydraulic oil and seal replacement", 1800000)],
    "CNC Fiber Laser Cutting Machine": [(-15, "Nozzle and protective window replaced", 420000)],
    "Industrial Injection Moulding Machine (250-Ton)": [(-40, "Barrel heater band replaced", 960000)],
}
BLOCKS = {
    "Hydraulic CNC Press Brake (160-Ton)": [(3, 5, "maintenance")],
    "CNC Milling Machine (3-Axis VMC)": [(12, 14, "personal")],
    "Industrial Packaging & Flow-Wrap Line": [(8, 10, "maintenance")],
}
SAVED = {"padmametal@makron.demo": ["CNC Milling Machine (3-Axis VMC)", "CNC Fiber Laser Cutting Machine"]}


def seed(stdout=None):
    from apps.accounts.models import User
    from apps.catalog.models import Category
    from apps.companies.models import Company

    from .models import Block, Machine, MaintenanceRecord, SavedMachine

    rows = json.loads((Path(__file__).parent / "demo_machines.json").read_text(encoding="utf-8"))
    today = timezone.localdate()
    for row in rows:
        row = dict(row)
        company = Company.objects.filter(name=row.pop("company")).first()
        if company is None:
            continue
        category = Category.objects.get(industry__name=row.pop("industry"), name=row.pop("category"))
        created = timezone.make_aware(datetime.combine(date.fromisoformat(row.pop("created")), time(10)))
        for key in ("last_service", "purchase_date"):
            row[key] = date.fromisoformat(row[key]) if row[key] else None
        machine, made = Machine.objects.update_or_create(company=company, name=row["name"],
                                                         defaults={**row, "category": category, "is_removed": False})
        Machine.objects.filter(pk=machine.pk).update(created_at=created)
        machine.blocks.all().delete()
        for start, end, reason in BLOCKS.get(machine.name, []):
            Block.objects.create(machine=machine, start=today + timedelta(days=start),
                                 end=today + timedelta(days=end), reason=reason)
        if made:
            for days_ago, text, cost in MAINTENANCE.get(machine.name, []):
                MaintenanceRecord.objects.create(machine=machine, date=today + timedelta(days=days_ago),
                                                 description=text, cost=cost)
        if stdout:
            stdout.write(f"{'Created' if made else 'Updated'} machine  {machine.name} ({company.name})")
    for email, names in SAVED.items():
        user = User.objects.filter(email=email).first()
        if user:
            for machine in Machine.objects.filter(name__in=names):
                SavedMachine.objects.get_or_create(user=user, machine=machine)
