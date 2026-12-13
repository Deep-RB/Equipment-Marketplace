"""Machine types the prototype added for its demo machines (CNC and sheet-metal
work under "Other", offset printing under "Pulp & Paper"). Administrators can
rename or hide them in the panel like any other category."""
from django.db import migrations

ADDED = [
    ("Other", "CNC Machining", "সিএনসি মেশিনিং"),
    ("Other", "Sheet Metal Forming", "শিট মেটাল ফর্মিং"),
    ("Other", "Grinding & Finishing", "গ্রাইন্ডিং ও ফিনিশিং"),
    ("Other", "Laser Cutting", "লেজার কাটিং"),
    ("Other", "Surface Finishing", "সারফেস ফিনিশিং"),
    ("Pulp & Paper", "Offset Printing", "অফসেট প্রিন্টিং"),
]


def add(apps, schema_editor):
    Industry = apps.get_model("catalog", "Industry")
    Category = apps.get_model("catalog", "Category")
    for industry_name, name, name_bn in ADDED:
        industry = Industry.objects.filter(name=industry_name).first()
        if industry is None:
            continue
        order = (Category.objects.filter(industry=industry).order_by("-order").values_list("order", flat=True)
                 .first() or 0) + 10
        Category.objects.get_or_create(industry=industry, name=name, defaults={"name_bn": name_bn, "order": order})


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_seed")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
