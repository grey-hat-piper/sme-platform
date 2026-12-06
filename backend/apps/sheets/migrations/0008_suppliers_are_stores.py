import re

import django.db.models.deletion
from django.db import migrations, models


def merge(apps, schema_editor):
    """Stores and suppliers are the same thing: move every Store (and its prices) onto a Supplier of the same name."""
    Store, Supplier, MarketPrice = (apps.get_model("sheets", n) for n in ("Store", "Supplier", "MarketPrice"))
    by_store = {}
    for st in Store.objects.all():
        has_prices = MarketPrice.objects.filter(store=st).exists()
        if not has_prices and re.match(r"^store \d+$", st.name.strip(), re.I):
            continue  # empty placeholder column
        sup = Supplier.objects.filter(name__iexact=st.name.strip()).first()
        if sup is None:
            sup = Supplier.objects.create(name=st.name.strip(), notes=st.notes or "")
        if not sup.track_prices:
            sup.track_prices = True
            sup.save(update_fields=["track_prices"])
        by_store[st.id] = sup.id
    seen = set()
    for mp in MarketPrice.objects.order_by("id"):
        sid = by_store.get(mp.store_id)
        if sid is None or (mp.product_id, sid) in seen:
            mp.delete()
            continue
        seen.add((mp.product_id, sid))
        mp.supplier_id = sid
        mp.save(update_fields=["supplier"])


class Migration(migrations.Migration):
    dependencies = [("sheets", "0007_accounts")]
    operations = [
        migrations.AddField("supplier", "track_prices", models.BooleanField(default=False)),
        migrations.AddField("marketprice", "supplier", models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, related_name="market_prices", to="sheets.supplier")),
        migrations.RunPython(merge, migrations.RunPython.noop),
    ]
