from datetime import date
from decimal import Decimal as D

from django.test import TestCase

from apps.billing import services as bs
from apps.billing.services import BillingError
from apps.finance import services as fin
from apps.finance.models import FinancialAccount
from apps.procurement import services as ps
from apps.procurement.tests.test_procurement import TODAY, active_contract, order, supplier


class BillingBase(TestCase):
    def setUp(self):
        self.c, self.ci = active_contract(qty="10", cost="4000", price="4800")
        self.bank = FinancialAccount.objects.create(name="GCB", account_type="bank", opening_balance=D("100000"))

    def invoice(self, qty="10", **kw):
        return bs.create_invoice(contract=self.c, date=TODAY, items=[dict(contract_item=self.ci, quantity=qty)], **kw)


class InvoiceRules(BillingBase):
    def test_tax_calculation_and_snapshot(self):
        inv = self.invoice()
        self.assertEqual(inv.subtotal, D("48000.00"))
        self.assertEqual(inv.vat_amount, D("9600.00"))      # 20% default rule
        self.assertEqual(inv.total, D("57600.00"))
        self.assertEqual(inv.withholding_expected, D("1440.00"))  # 3% of subtotal
        # changing the rule later never alters the issued invoice
        rule = bs.active_rule("vat_sales"); rule.rate = D("15"); rule.save()
        inv.refresh_from_db()
        self.assertEqual(inv.vat_amount, D("9600.00"))

    def test_partial_invoicing_and_quantity_cap(self):
        self.invoice("6")
        with self.assertRaises(BillingError):
            self.invoice("5")
        self.invoice("4")
        with self.assertRaises(BillingError):
            self.invoice("1")
        self.invoice("1", authorise_excess=True, excess_reason="Extra unit agreed")

    def test_manual_vat_adjustment_keeps_original(self):
        inv = self.invoice()
        with self.assertRaises(BillingError):
            bs.adjust_invoice_tax(inv, new_vat="9000", reason="")
        bs.adjust_invoice_tax(inv, new_vat="9000", reason="Director revised")
        inv.refresh_from_db()
        self.assertEqual((inv.original_vat, inv.vat_amount, inv.total), (D("9600.00"), D("9000.00"), D("57000.00")))
        self.assertTrue(inv.vat_adjusted)

    def test_draft_contract_cannot_be_invoiced(self):
        self.c.status = "draft"; self.c.save()
        with self.assertRaises(BillingError):
            self.invoice()


class Payments(BillingBase):
    def test_withholding_settles_invoice_but_is_not_cash(self):
        inv = self.invoice()
        p = bs.record_customer_payment(customer=self.c.customer, date=TODAY, account=self.bank, cash_amount="56160",
                                       withholding_amount="1440", allocations=[dict(invoice=inv, amount="57600")])
        self.assertEqual(bs.invoice_outstanding(inv), D("0.00"))
        self.assertEqual(bs.invoice_status(inv), "paid")
        self.assertEqual(fin.account_balance(self.bank), D("156160.00"))  # only cash hit the account
        self.assertEqual(bs.payment_unallocated(p), D("0.00"))

    def test_overpayment_becomes_customer_advance_and_can_be_allocated(self):
        inv = self.invoice("5")  # total 28800
        p = bs.record_customer_payment(customer=self.c.customer, date=TODAY, account=self.bank, cash_amount="30000",
                                       allocations=[dict(invoice=inv, amount="28800")])
        self.assertEqual(bs.payment_unallocated(p), D("1200.00"))
        self.assertEqual(bs.position_figures()["customer_advances"], D("1200.00"))
        inv2 = self.invoice("5")
        bs.allocate_payment(p, inv2, "1200")
        self.assertEqual(bs.payment_unallocated(p), D("0.00"))

    def test_cannot_allocate_more_than_outstanding_or_received(self):
        inv = self.invoice("5")
        with self.assertRaises(BillingError):
            bs.record_customer_payment(customer=self.c.customer, date=TODAY, account=self.bank, cash_amount="100000",
                                       allocations=[dict(invoice=inv, amount="99999")])
        with self.assertRaises(BillingError):
            bs.record_customer_payment(customer=self.c.customer, date=TODAY, account=self.bank, cash_amount="100",
                                       allocations=[dict(invoice=inv, amount="500")])

    def test_reversal_restores_receivable_and_cash(self):
        inv = self.invoice("5")
        p = bs.record_customer_payment(customer=self.c.customer, date=TODAY, account=self.bank, cash_amount="28800",
                                       allocations=[dict(invoice=inv, amount="28800")])
        with self.assertRaises(BillingError):
            bs.void_invoice(inv, reason="mistake")  # paid: must reverse payment first
        bs.void_customer_payment(p, reason="bounced")
        self.assertEqual(bs.invoice_outstanding(inv), D("28800.00"))
        self.assertEqual(fin.account_balance(self.bank), D("100000.00"))
        bs.void_invoice(inv, reason="mistake")
        inv.refresh_from_db()
        self.assertEqual(bs.invoice_status(inv), "void")


class Expenses(BillingBase):
    def test_expense_posts_to_cash_book_and_blocks_double_count(self):
        e = bs.create_expense(date=TODAY, category="transport", description="Delivery fuel", amount="500", account=self.bank, contract=self.c)
        self.assertEqual(fin.account_balance(self.bank), D("99500.00"))
        po = order(self.c, self.ci, supplier(), qty="1", price="700")
        ps.pay_supplier(po, date=TODAY, amount="700", account=self.bank)
        with self.assertRaises(BillingError):
            bs.create_expense(date=TODAY, category="other", description="same as supplier", amount="700", account=self.bank, contract=self.c)
        bs.void_expense(e, reason="entered twice")
        self.assertEqual(fin.account_balance(self.bank), D("99300.00"))


class Profitability(BillingBase):
    def test_profit_excludes_vat_and_withholding(self):
        po = order(self.c, self.ci, supplier(), qty="10", price="4000")  # cost 40000
        inv = self.invoice()  # revenue 48000, VAT 9600
        bs.create_expense(date=TODAY, category="transport", description="Fuel", amount="1000", account=self.bank, contract=self.c)
        r = bs.contract_profitability(self.c)
        self.assertEqual(r["revenue"], "48000.00")
        self.assertEqual(r["gross_profit"], "8000.00")
        self.assertEqual(r["net_profit"], "7000.00")
        self.assertEqual(r["basis"], "estimated")
        self.assertEqual(r["tax"]["vat_collected_on_invoices"], "9600.00")
        self.assertEqual(r["balances"]["outstanding_receivable"], "57600.00")

    def test_position_includes_receivable_and_vat_payable(self):
        self.invoice()
        pos = fin.financial_position()
        labels = {l["label"]: l["amount"] for l in pos["assets"]["lines"] + pos["liabilities"]["lines"]}
        self.assertEqual(labels["Customer receivables"], "57600.00")
        self.assertEqual(pos["liabilities"]["total"], "9600.00")

    def test_price_revision_history_and_quote_comparison(self):
        bs.revise_price(self.ci, new_price="5000", confirmed_by="Director", note="Revised")
        self.ci.refresh_from_db()
        self.assertEqual(self.ci.unit_selling_price, D("5000.00"))
        q = bs.quote_vs_invoice(self.c)
        self.assertEqual(q["items"][0]["first_quote_price"], "4800.00")
        self.assertEqual(q["totals"]["profit_change"], "2000.00")

    def test_share_split_is_a_proposal_from_configuration(self):
        bs.set_share_scheme(name="Default", contractor_pct="60", departments=[dict(name="A", pct="50"), dict(name="B", pct="50")])
        s = bs.share_split(D("10000"))
        self.assertEqual(s["contractor_amount"], "6000.00")
        self.assertEqual(s["departments"][0]["amount"], "2000.00")
        with self.assertRaises(BillingError):
            bs.set_share_scheme(name="x", contractor_pct="60", departments=[dict(name="A", pct="120")])


class TaxSummary(BillingBase):
    def test_summary_and_adjustments(self):
        inv = self.invoice()
        bs.adjust_invoice_tax(inv, new_vat="9000", reason="Director revised")
        t = bs.tax_summary()
        self.assertEqual(t["output_vat_on_sales"], "9000.00")
        self.assertEqual(len(t["manual_adjustments"]), 1)
        bs.pay_tax(date=TODAY, amount="4000", account=self.bank)
        self.assertEqual(bs.position_figures()["vat_payable"], D("5000.00"))
