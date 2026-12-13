"""The industries and categories the site started with (from the prototype),
with their Bangla names. Stored next to this file so the data never changes."""
import json
from pathlib import Path

from django.db import migrations


def seed(apps, schema_editor):
    Industry = apps.get_model("catalog", "Industry")
    Category = apps.get_model("catalog", "Category")
    data = json.loads((Path(__file__).parent / "seed_0002.json").read_text(encoding="utf-8"))
    for i, row in enumerate(data, 1):
        industry, _ = Industry.objects.get_or_create(
            name=row["name"], defaults={"name_bn": row["name_bn"], "icon": row["icon"], "order": i * 10})
        for j, cat in enumerate(row["categories"], 1):
            Category.objects.get_or_create(industry=industry, name=cat["name"],
                                           defaults={"name_bn": cat["name_bn"], "order": j * 10})


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
