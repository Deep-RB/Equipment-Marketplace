"""The site text the project started with (from the prototype), with Bangla.
Stored next to this file so the data never changes."""
import json
from pathlib import Path

from django.db import migrations


def seed(apps, schema_editor):
    data = json.loads((Path(__file__).parent / "seed_0002.json").read_text(encoding="utf-8"))
    for model, key in (("HeroPill", "pills"), ("Feature", "features"), ("Step", "steps"), ("Reason", "reasons"),
                       ("Faq", "faq")):
        Model = apps.get_model("content", model)
        if not Model.objects.exists():
            for i, row in enumerate(data[key], 1):
                Model.objects.create(order=i * 10, **row)
    PageBanner = apps.get_model("content", "PageBanner")
    for row in data["banners"]:
        PageBanner.objects.get_or_create(page=row["page"], defaults=row)
    SiteSettings = apps.get_model("content", "SiteSettings")
    SiteSettings.objects.get_or_create(pk=1, defaults=data["settings"])


class Migration(migrations.Migration):
    dependencies = [("content", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
