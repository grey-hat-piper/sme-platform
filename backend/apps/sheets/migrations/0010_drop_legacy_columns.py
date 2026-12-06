from django.db import migrations


class Migration(migrations.Migration):
    """Store prices now live in MarketPrice (copied across before this ran); sheet status lives on the contract."""
    dependencies = [("sheets", "0009_drop_store")]
    operations = [
        migrations.RemoveField("pricesheet", "store_labels"),
        migrations.RemoveField("pricesheet", "status"),
        migrations.RemoveField("sheetitem", "store_prices"),
    ]
