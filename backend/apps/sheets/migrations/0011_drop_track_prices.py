from django.db import migrations


class Migration(migrations.Migration):
    """Market prices are entered per product (each product lists the suppliers that quoted it)."""
    dependencies = [("sheets", "0010_drop_legacy_columns")]
    operations = [migrations.RemoveField("supplier", "track_prices")]
