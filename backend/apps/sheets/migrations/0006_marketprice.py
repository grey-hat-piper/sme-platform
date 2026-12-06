import re

import django.db.models.deletion
from django.db import migrations, models


def copy_sheet_prices(apps, schema_editor):
    """Move the per-sheet store prices into the product-level Market Prices table (latest sheet wins).
    Generic column names (STORE 1, UNIT PRICE (01) ...) become 'Store 1'... ; real store names are kept."""
    Store, Product, MarketPrice, SheetItem = (apps.get_model("sheets", n) for n in ("Store", "Product", "MarketPrice", "SheetItem"))
    existing = {s.name.strip().lower(): s for s in Store.objects.all()}
    cache = {}

    def store_for(label, pos):
        m = re.match(r"^\s*(?:store|unit price)\s*\(?0*(\d+)\)?\s*$", label or "", re.I)
        name = f"Store {int(m.group(1))}" if m else (label or f"Store {pos + 1}").strip()
        key = name.lower()
        if key not in existing:
            existing[key] = Store.objects.create(name=name, notes="Created from your imported price sheets. Rename it to the real store.")
        return existing[key]

    for it in SheetItem.objects.select_related("sheet").exclude(product=None).order_by("sheet__id", "line_no"):
        labels = it.sheet.store_labels or []
        for pos, val in enumerate(it.store_prices or []):
            try:
                price = None if val in (None, "", "-") else round(float(val), 2)
            except (TypeError, ValueError):
                price = None
            if price is None:
                continue
            label = labels[pos] if pos < len(labels) else f"Store {pos + 1}"
            store = cache.get((label, pos)) or cache.setdefault((label, pos), store_for(label, pos))
            MarketPrice.objects.update_or_create(product_id=it.product_id, store=store, defaults={"price": price})


class Migration(migrations.Migration):

    dependencies = [("sheets", "0005_customer_product_brand_sheetitem_brand_and_more")]

    operations = [
        migrations.CreateModel(
            name="MarketPrice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("price", models.DecimalField(decimal_places=2, max_digits=14)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="market_prices", to="sheets.product")),
                ("store", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="market_prices", to="sheets.store")),
            ],
            options={"ordering": ["store_id"]},
        ),
        migrations.AddConstraint(
            model_name="marketprice",
            constraint=models.UniqueConstraint(fields=("product", "store"), name="uniq_marketprice_product_store"),
        ),
        migrations.RunPython(copy_sheet_prices, migrations.RunPython.noop),
    ]
