import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("sheets", "0008_suppliers_are_stores")]
    operations = [
        migrations.RemoveConstraint("marketprice", "uniq_marketprice_product_store"),
        migrations.RemoveField("marketprice", "store"),
        migrations.AlterField("marketprice", "supplier", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="market_prices", to="sheets.supplier")),
        migrations.AlterModelOptions("marketprice", options={"ordering": ["supplier_id"]}),
        migrations.AddConstraint("marketprice", models.UniqueConstraint(fields=("product", "supplier"), name="uniq_marketprice_product_supplier")),
        migrations.DeleteModel("Store"),
    ]
