from django.db import migrations, models


class Migration(migrations.Migration):
    """Quantities are whole numbers (no data had fractions)."""
    dependencies = [("sheets", "0011_drop_track_prices")]
    operations = [migrations.AlterField("sheetitem", "quantity", models.PositiveIntegerField(default=1))]
