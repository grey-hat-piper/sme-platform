from decimal import Decimal as D

from django.test import TestCase

from apps.sheets import services as sv


def sample():
    return sv.save_sheet(dict(title="T", transport=D("500"), items=[
        dict(item="DESKTOP", quantity=D("1"), store_prices=["13899", "12600", "15812", "13000"], buying_price=D("11000"), director_price=D("15440"), selling_price=D("18900")),
        dict(item="LAPTOP", quantity=D("1"), store_prices=[None, None, None, None], buying_price=D("7500"), director_price=D("11930"), selling_price=D("16800"))]))


class Sheets(TestCase):
    def test_totals_match_excel_formulas(self):
        t = sv.totals(sample())
        self.assertEqual((t["total_buying"], t["total_director"], t["total_sale"]), ("19000.00", "27370.00", "35700.00"))
        self.assertEqual(t["profit"], "8370.00")
        self.assertEqual((t["vat"], t["net_total"], t["withholding"], t["remaining"]), ("7140.00", "42840.00", "1071.00", "34629.00"))
        self.assertEqual(t["shared_to_departments"], "7259.00")

    def test_average_ignores_missing_stores(self):
        s = sample()
        rows = [sv.item_row(i) for i in s.items.all()]
        self.assertEqual(rows[0]["avg_price"], "13827.75")
        self.assertIsNone(rows[1]["avg_price"])

    def test_export_has_formulas_and_roundtrips(self):
        import io
        s = sample()
        data = sv.export_xlsx(s)
        s2 = sv.import_xlsx(io.BytesIO(data))
        self.assertEqual(sv.totals(s2), sv.totals(s))
        self.assertEqual(s2.items.count(), 2)

    def test_bulk_override_absorbs_transport(self):
        s = sv.save_sheet(dict(title="T", transport=D("500"), items=[
            dict(item="A", quantity=D("1"), buying_price=D("11000")),
            dict(item="B", quantity=D("1"), buying_price=D("9000"), bulk_buying_override=D("8500"))]))
        self.assertEqual(sv.totals(s)["total_buying"], "20000.00")
        s2 = sv.import_xlsx(__import__("io").BytesIO(sv.export_xlsx(s)))
        self.assertEqual(sv.totals(s2)["total_buying"], "20000.00")


class Contracts(TestCase):
    def test_contract_gets_reference_sheet_and_stage_dates(self):
        c = sv.create_contract(dict(title="Provisions for office"))
        c2 = sv.create_contract(dict(title="Laptops"))
        self.assertTrue(c.reference.startswith("SME-") and c.reference.endswith("-001"))
        self.assertTrue(c2.reference.endswith("-002"))
        self.assertEqual(c.sheet.title, "Provisions for office")
        self.assertIsNone(c.purchased_date)
        sv.update_contract(c, dict(status="purchased"))
        self.assertIsNotNone(c.purchased_date)
        self.assertIsNone(c.delivered_date)
        self.assertEqual(sv.contract_summary(c)["items"], 0)


class DashboardTests(TestCase):
    def test_dashboard_totals(self):
        c = sv.create_contract(dict(title="A"))
        sv.save_sheet(dict(title="A", transport=D("0"), items=[dict(item="X", quantity=D("2"), buying_price=D("10"), director_price=D("15"), selling_price=D("20"))]), c.sheet)
        c2 = sv.create_contract(dict(title="B"))
        sv.update_contract(c2, dict(status="paid"))
        d = sv.dashboard()
        self.assertEqual(d["kpis"]["contracts"], 2)
        self.assertEqual(d["kpis"]["sale"], "40.00")
        self.assertEqual(d["kpis"]["profit"], "10.00")
        self.assertEqual(d["by_status"]["paid"]["count"], 1)
        self.assertEqual(d["top_products"][0]["name"], "X")
        self.assertEqual(len(d["monthly"]), 1)
