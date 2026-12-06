from datetime import date, timedelta
from decimal import Decimal as D

from django.test import TestCase

from apps.sheets import ledger
from apps.sheets.models import Account, Transaction


class Ledger(TestCase):
    def setUp(self):
        self.acc = Account.objects.create(name="GCB", opening_balance=D("1000"))

    def test_balance_and_loan_lifecycle(self):
        loan = ledger.create_loan(dict(lender="Bank", kind="loan", principal=D("10000"), interest_rate=D("10"), date_taken=date.today(),
                                       due_date=date.today() + timedelta(days=10), account=self.acc))
        s = ledger.summary()
        self.assertEqual((s["kpis"]["cash"], s["kpis"]["owed"], s["kpis"]["net"]), ("11000.00", "11000.00", "0.00"))
        self.assertEqual(len(s["due_soon"]), 1)
        ledger.repay(loan, dict(account=self.acc, date=date.today(), amount=D("4000")))
        f = ledger.loan_figures(loan)
        self.assertEqual((f["repaid"], f["outstanding"], f["status"]), (D("4000.00"), D("7000.00"), "open"))
        self.assertEqual(ledger.summary()["kpis"]["cash"], "7000.00")
        ledger.repay(loan, dict(account=self.acc, date=date.today(), amount=D("7000")))
        self.assertEqual(ledger.loan_figures(loan)["status"], "settled")

    def test_capital_is_not_owed_and_expense_reduces_cash(self):
        ledger.create_loan(dict(lender="Owner", kind="capital", principal=D("5000"), date_taken=date.today(), account=self.acc))
        Transaction.objects.create(account=self.acc, date=date.today(), direction="out", amount=D("250"), category="Fuel")
        s = ledger.summary()
        self.assertEqual((s["kpis"]["cash"], s["kpis"]["owed"]), ("5750.00", "0.00"))
        self.assertEqual(s["spending"][0]["name"], "Fuel")

    def test_contract_payment_is_income_and_marks_paid(self):
        from apps.sheets import services as sv
        c = sv.create_contract(dict(title="T"))
        sv.save_sheet(dict(title="T", items=[dict(item="X", quantity=D("1"), selling_price=D("1000"), buying_price=D("500"), director_price=D("700"))]), c.sheet)
        c.refresh_from_db()
        self.assertEqual(ledger.contract_position(c)["expected"], "1170.00")  # 1000 + 20% VAT - 3% withholding
        ledger.record_contract_payment(c, dict(account=self.acc, date=date.today(), amount=D("500")))
        self.assertEqual(ledger.contract_position(c)["balance"], "670.00")
        self.assertEqual(ledger.summary()["kpis"]["cash"], "1500.00")
        ledger.record_contract_payment(c, dict(account=self.acc, date=date.today(), amount=D("670")))
        c.refresh_from_db()
        self.assertEqual(c.status, "paid")

    def test_delivered_date_advances_status(self):
        from apps.sheets import services as sv
        c = sv.create_contract(dict(title="T"))
        sv.update_contract(c, {"delivered_date": date.today()})
        self.assertEqual(c.status, "delivered")
