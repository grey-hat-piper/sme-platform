from datetime import date, timedelta
from decimal import Decimal as D

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.authentication import SupabaseUser
from apps.contracts import services as cs
from apps.contracts.models import ContractItem, Customer
from apps.finance import services as fin
from apps.finance.models import FinancialAccount
from apps.procurement import services as ps
from apps.procurement.models import PriceRequirement, Supplier, SupplierQuotation

TODAY = date(2026, 11, 30)


def active_contract(qty="10", cost="4000", price="4800"):
    cust = Customer.objects.create(name="Demo Ministry (fictional)", category="government")
    c = cs.create_contract(customer=cust, title="Demo laptops", contract_date=TODAY)
    ci = ContractItem.objects.create(contract=c, line_no=1, description="Laptop", quantity_required=D(qty),
                                     estimated_unit_cost=D(cost), unit_selling_price=D(price))
    cs.change_status(c, "active")
    return c, ci


def supplier(name="Demo Vendor A (fictional)"):
    return Supplier.objects.create(name=name)


def order(c, ci, sup, qty="10", price="4000", **kw):
    return ps.create_procurement(contract=c, supplier=sup, purchase_date=TODAY,
                                 items=[dict(contract_item=ci, quantity_ordered=qty, agreed_unit_price=price)], **kw)


class SupplierComparison(TestCase):  # Scenario B
    def test_three_quotes_compared_and_nothing_auto_selected(self):
        req = PriceRequirement.objects.create(product_name="Laptop i5", quantity=D("10"))
        for name, price, transport in [("A", "4000", "300"), ("B", "3800", "800"), ("C", "4200", "0")]:
            SupplierQuotation.objects.create(requirement=req, supplier=supplier(name), quoted_unit_price=D(price),
                                             transport_cost=D(transport), quotation_date=TODAY)
        cmp = ps.compare_quotations(req)
        st = cmp["stats"]
        self.assertEqual((st["lowest_unit_price"], st["highest_unit_price"], st["average_unit_price"]),
                         ("3800.00", "4200.00", "4000.00"))
        self.assertEqual(st["unit_price_spread"], "400.00")
        # totals: A 40300, B 38800, C 42000 -> cheapest TOTAL is B
        self.assertEqual([o["supplier"] for o in cmp["options"]], ["B", "A", "C"])
        self.assertEqual(cmp["options"][1]["difference_from_lowest_total"], "1500.00")
        self.assertIsNone(cmp["preferred_quotation"])  # not auto-selected
        self.assertIsNone(cmp["estimated_total_procurement_cost"])

    def test_owner_must_choose_and_give_a_reason(self):
        req = PriceRequirement.objects.create(product_name="Laptop", quantity=D("1"))
        q1 = SupplierQuotation.objects.create(requirement=req, supplier=supplier("A"), quoted_unit_price=D("10"), quotation_date=TODAY)
        q2 = SupplierQuotation.objects.create(requirement=req, supplier=supplier("B"), quoted_unit_price=D("5"), quotation_date=TODAY)
        with self.assertRaises(ps.ProcurementError):
            ps.select_supplier(req, q1, reason="  ")
        ps.select_supplier(req, q1, reason="Better warranty, local service")  # not the cheapest: allowed
        cmp = ps.compare_quotations(req)
        self.assertEqual(cmp["preferred_quotation"], q1.pk)
        self.assertEqual(cmp["estimated_total_procurement_cost"], "10.00")
        other = PriceRequirement.objects.create(product_name="X", quantity=D("1"))
        with self.assertRaises(ps.ProcurementError):
            ps.select_supplier(other, q2, reason="wrong requirement")


class PartialDelivery(TestCase):  # Scenarios D and F
    def setUp(self):
        self.c, self.ci = active_contract("10")
        self.po = order(self.c, self.ci, supplier())
        self.pi = self.po.items.get()

    def test_buy_ten_receive_ten_deliver_six_leaves_four(self):
        ps.receive_goods(self.po, date=TODAY, items=[dict(procurement_item=self.pi, quantity_received="10")])
        ps.create_delivery(contract=self.c, date=TODAY, items=[dict(contract_item=self.ci, quantity_delivered="6")],
                           destination="Demo Warehouse", recipient="Officer X")
        row = ps.contract_progress(self.c)["items"][0]
        self.assertEqual((row["quantity_ordered"], row["quantity_received"], row["quantity_delivered"]),
                         ("10.000", "10.000", "6.000"))
        self.assertEqual(row["outstanding_to_deliver"], "4.000")
        self.assertEqual(row["received_not_delivered"], "4.000")
        self.assertFalse(ps.contract_progress(self.c)["all_delivered"])

    def test_delivery_before_payment_is_allowed_and_unpaid(self):  # Scenario F
        ps.receive_goods(self.po, date=TODAY, items=[dict(procurement_item=self.pi, quantity_received="10")])
        ps.create_delivery(contract=self.c, date=TODAY, items=[dict(contract_item=self.ci, quantity_delivered="10")])
        self.assertEqual(ps.po_summary(self.po)["payment_status"], "unpaid")
        self.assertTrue(ps.contract_progress(self.c)["all_delivered"])

    def test_cannot_deliver_more_than_received_or_required_without_authorisation(self):
        ps.receive_goods(self.po, date=TODAY, items=[dict(procurement_item=self.pi, quantity_received="5")])
        with self.assertRaises(ps.ProcurementError):
            ps.create_delivery(contract=self.c, date=TODAY, items=[dict(contract_item=self.ci, quantity_delivered="6")])
        with self.assertRaises(ps.ProcurementError):  # authorisation needs a reason
            ps.create_delivery(contract=self.c, date=TODAY, authorise_excess=True,
                               items=[dict(contract_item=self.ci, quantity_delivered="6")])
        d = ps.create_delivery(contract=self.c, date=TODAY, authorise_excess=True, excess_reason="Direct from supplier",
                               items=[dict(contract_item=self.ci, quantity_delivered="6")])
        self.assertTrue(d.excess_authorised)

    def test_cannot_receive_more_than_ordered(self):
        with self.assertRaises(ps.ProcurementError):
            ps.receive_goods(self.po, date=TODAY, items=[dict(procurement_item=self.pi, quantity_received="11")])

    def test_cannot_over_order_without_authorisation(self):
        with self.assertRaises(ps.ProcurementError):
            order(self.c, self.ci, supplier("B"), qty="1")  # 10 already ordered of 10 required

    def test_voiding_a_delivery_restores_outstanding(self):
        ps.receive_goods(self.po, date=TODAY, items=[dict(procurement_item=self.pi, quantity_received="10")])
        d = ps.create_delivery(contract=self.c, date=TODAY, items=[dict(contract_item=self.ci, quantity_delivered="6")])
        with self.assertRaises(ps.ProcurementError):
            ps.void_delivery(d, reason="")
        ps.void_delivery(d, reason="Entered on wrong contract")
        self.assertEqual(ps.contract_progress(self.c)["items"][0]["outstanding_to_deliver"], "10.000")

    def test_cannot_void_receipt_if_already_delivered(self):
        r = ps.receive_goods(self.po, date=TODAY, items=[dict(procurement_item=self.pi, quantity_received="10")])
        ps.create_delivery(contract=self.c, date=TODAY, items=[dict(contract_item=self.ci, quantity_delivered="6")])
        with self.assertRaises(ps.ProcurementError):
            ps.void_receipt(r, reason="mistake")
        r.refresh_from_db()
        self.assertFalse(r.voided)  # rolled back

    def test_draft_contract_cannot_be_procured(self):
        cust = Customer.objects.create(name="Other", category="private")
        c2 = cs.create_contract(customer=cust, title="Draft", contract_date=TODAY)
        ci2 = ContractItem.objects.create(contract=c2, line_no=1, description="X", quantity_required=D("1"))
        with self.assertRaises(ps.ProcurementError):
            order(c2, ci2, supplier("Z"), qty="1")


class SupplierCredit(TestCase):  # Scenario G
    def setUp(self):
        self.c, self.ci = active_contract("10")
        self.po = order(self.c, self.ci, supplier(), price="4000", additional_charges="500",
                        payment_due_date=TODAY - timedelta(days=1))
        self.bank = FinancialAccount.objects.create(name="GCB", account_type="bank", opening_balance=D("50000"))

    def test_two_instalments_reduce_payable_and_cash(self):
        self.assertEqual(ps.po_total(self.po), D("40500.00"))
        self.assertEqual(D(fin.financial_position()["liabilities"]["total"]), D("40500.00"))  # payable visible before paying
        ps.pay_supplier(self.po, amount="15000", date=TODAY, account=self.bank, kind="deposit")
        self.assertEqual(ps.po_summary(self.po)["payment_status"], "partially_paid")
        self.assertEqual(ps.po_outstanding(self.po), D("25500.00"))
        p2 = ps.pay_supplier(self.po, amount="25500", date=TODAY, account=self.bank, kind="final")
        self.assertEqual(ps.po_summary(self.po)["payment_status"], "paid")
        self.assertEqual(ps.po_outstanding(self.po), D("0.00"))
        self.assertEqual(fin.account_balance(self.bank), D("9500.00"))
        self.assertEqual(D(fin.financial_position()["liabilities"]["total"]), D("0.00"))
        self.assertEqual(p2.transaction.category.code, "supplier_payment")

    def test_cannot_overpay_or_overdraw(self):
        with self.assertRaises(ps.ProcurementError):
            ps.pay_supplier(self.po, amount="40501", date=TODAY, account=self.bank)
        poor = FinancialAccount.objects.create(name="Cash", account_type="cash", opening_balance=D("10"))
        with self.assertRaises(fin.FinanceError):
            ps.pay_supplier(self.po, amount="100", date=TODAY, account=poor)
        self.assertEqual(ps.po_paid(self.po), D("0.00"))

    def test_overdue_flag_and_supplier_balances(self):
        self.assertTrue(ps.po_summary(self.po)["payment_overdue"])
        row = ps.supplier_balances()[0]
        self.assertEqual((row["outstanding"], row["overdue"]), ("40500.00", "40500.00"))

    def test_reversing_a_payment_restores_the_balance(self):
        p = ps.pay_supplier(self.po, amount="1000", date=TODAY, account=self.bank)
        ps.void_payment(p, reason="Paid wrong supplier")
        self.assertEqual(ps.po_outstanding(self.po), D("40500.00"))
        self.assertEqual(fin.account_balance(self.bank), D("50000.00"))

    def test_idempotent_payment(self):
        a = ps.pay_supplier(self.po, amount="1000", date=TODAY, account=self.bank, idempotency_key="pay-1")
        b = ps.pay_supplier(self.po, amount="1000", date=TODAY, account=self.bank, idempotency_key="pay-1")
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(ps.po_paid(self.po), D("1000.00"))

    def test_cancel_blocked_while_payments_exist(self):
        p = ps.pay_supplier(self.po, amount="1000", date=TODAY, account=self.bank)
        with self.assertRaises(ps.ProcurementError):
            ps.cancel_procurement(self.po, reason="changed mind")
        ps.void_payment(p, reason="refunded")
        ps.cancel_procurement(self.po, reason="changed mind")
        self.assertEqual(D(fin.financial_position()["liabilities"]["total"]), D("0.00"))


@override_settings(OWNER_EMAILS=["owner@x.com"])
class Api(TestCase):
    def test_flow_over_http(self):
        c = APIClient()
        c.force_authenticate(user=SupabaseUser({"sub": "u", "email": "owner@x.com"}))
        contract, ci = active_contract("10")
        sup = c.post("/api/suppliers/", {"name": "Demo Vendor (fictional)", "location": "Demo Market"}, format="json").json()
        r = c.post("/api/procurements/", {"contract": contract.pk, "supplier": sup["id"], "purchase_date": "2026-11-30",
                                         "items": [{"contract_item": ci.pk, "quantity_ordered": "10", "agreed_unit_price": "4000"}]},
                   format="json")
        self.assertEqual(r.status_code, 201, r.content)
        po = r.json()
        self.assertEqual(po["reference"], "PO-2026-001")
        self.assertEqual(po["summary"]["outstanding_balance"], "40000.00")
        bad = c.post(f"/api/procurements/{po['id']}/receipts/", {"date": "2026-11-30", "items": [
            {"procurement_item": po["items"][0]["id"], "quantity_received": "99"}]}, format="json")
        self.assertEqual(bad.status_code, 400)  # business-rule error is a clean 400
        self.assertEqual(c.get(f"/api/contracts/{contract.pk}/progress/").status_code, 200)
        self.assertEqual(c.delete(f"/api/procurements/{po['id']}/").status_code, 405)
        anon = APIClient()
        self.assertIn(anon.get("/api/suppliers/").status_code, (401, 403))
