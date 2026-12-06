import django.db.models.deletion
from django.db import migrations, models

MONEY = dict(max_digits=14, decimal_places=2)


class Migration(migrations.Migration):
    dependencies = [("sheets", "0006_marketprice")]
    operations = [
        migrations.CreateModel(name="Account", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("name", models.CharField(max_length=120, unique=True)),
            ("kind", models.CharField(choices=[("bank", "Bank"), ("momo", "Mobile money"), ("cash", "Cash"), ("other", "Other")], default="bank", max_length=10)),
            ("opening_balance", models.DecimalField(default=0, **MONEY)),
            ("notes", models.CharField(blank=True, max_length=300)),
            ("is_active", models.BooleanField(default=True)),
        ], options={"ordering": ["name"]}),
        migrations.CreateModel(name="Loan", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("lender", models.CharField(max_length=160)),
            ("kind", models.CharField(choices=[("loan", "Loan"), ("credit", "Supplier credit"), ("advance", "Customer advance"), ("capital", "Owner capital / investment")], default="loan", max_length=10)),
            ("principal", models.DecimalField(**MONEY)),
            ("interest_rate", models.DecimalField(decimal_places=2, default=0, max_digits=6)),
            ("date_taken", models.DateField()),
            ("due_date", models.DateField(blank=True, null=True)),
            ("account", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="sheets.account")),
            ("purpose", models.CharField(blank=True, max_length=200)),
            ("notes", models.TextField(blank=True)),
        ], options={"ordering": ["-date_taken", "-id"]}),
        migrations.CreateModel(name="Transaction", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
            ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transactions", to="sheets.account")),
            ("date", models.DateField()),
            ("direction", models.CharField(choices=[("in", "Money in"), ("out", "Money out")], max_length=3)),
            ("amount", models.DecimalField(**MONEY)),
            ("category", models.CharField(blank=True, max_length=60)),
            ("party", models.CharField(blank=True, max_length=160)),
            ("description", models.CharField(blank=True, max_length=300)),
            ("contract", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="sheets.supplycontract")),
            ("loan", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="transactions", to="sheets.loan")),
        ], options={"ordering": ["-date", "-id"]}),
    ]
