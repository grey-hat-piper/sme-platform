from datetime import date
from decimal import Decimal as D

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.authentication import SupabaseUser
from apps.contracts import services
from apps.contracts.models import Contract, ContractItem, Customer
from apps.finance import services as fin
from apps.finance.models import FinancialAccount, FundingSource

TODAY = date(2026, 11, 30)


def customer(name="Demo Ministry (fictional)", cat="government"):
    return Customer.objects.create(name=name, category=cat)


def contract(cust=None, **kw):
    return services.create_contract(customer=cust or customer(), title="Supply of laptops (demo)",
                                    contract_date=TODAY, contract_value=D("0"), **kw)


def item(c, desc, qty, cost, price):
    n = (c.items.count() or 0) + 1
    return ContractItem.objects.create(contract=c, line_no=n, description=desc, quantity_required=D(qty),
                                       estimated_unit_cost=D(cost), unit_selling_price=D(price))


class ContractCreation(TestCase):  # Scenario A
    def test_three_products_with_independent_lines_and_auto_reference(self):
        c = contract()
        self.assertEqual(c.reference, "SME-2026-001")
        self.assertEqual(contract(customer("Other Assembly", "mmda")).reference, "SME-2026-002")
        item(c, "Laptop i5 16GB", 10, "4000", "4800")
        item(c, "Printer laser", 5, "1500", "1800")
        item(c, "UPS 1kVA", 8, "600", "750")
        self.assertEqual([i.line_no for i in c.items.all()], [1, 2, 3])
        s = services.contract_summary(c)
        self.assertEqual(s["items_selling_total"], "63000.00")  # 48000 + 9000 + 6000
        self.assertEqual(s["estimated_procurement_cost"], "52300.00")  # 40000 + 7500 + 4800
        self.assertEqual(s["estimated_gross_profit"], "10700.00")
        self.assertEqual(s["item_count"], 3)

    def test_category_derives_from_customer(self):
        self.assertEqual(contract(customer("A Corp", "private")).category, "private")

    def test_status_rules(self):
        c = contract()
        with self.assertRaises(services.ContractError):  # cannot activate with no products
            services.change_status(c, "active")
        item(c, "Laptop", 1, "1", "2")
        services.change_status(c, "active")
        with self.assertRaises(services.ContractError):  # cancel needs a reason
            services.change_status(c, "cancelled")
        services.change_status(c, "completed")
        with self.assertRaises(services.ContractError):  # completed is final
            services.change_status(c, "active")
        c.refresh_from_db()
        with self.assertRaises(services.ContractError):
            services.require_editable(c)


class FundingAllocation(TestCase):  # Scenario C (owner funds + company loan; supplier credit is Phase 3)
    def setUp(self):
        self.bank = FinancialAccount.objects.create(name="GCB", account_type="bank")
        self.c = contract()
        item(self.c, "Laptop", 10, "4000", "4800")

    def test_sources_stay_separate_and_reconcile(self):
        owner = fin.record_funding(source=FundingSource.OWNER_INVESTMENT, amount="20000", date=TODAY, account=self.bank)
        loan = fin.create_loan(lender="ABC Bank", loan_type="company", principal="30000", interest_and_charges="3000",
                               date_received=TODAY, receiving_account=self.bank)
        services.allocate_funding(self.c, amount="15000", date=TODAY, funding=owner)
        services.allocate_funding(self.c, amount="25000", date=TODAY, loan=loan)
        fb = services.funding_breakdown(self.c)
        by = {l["source"]: l for l in fb["lines"]}
        self.assertEqual(by["owner_investment"]["allocated"], "15000.00")
        self.assertEqual(by["company_loan"]["allocated"], "25000.00")
        self.assertEqual(by["personal_loan"]["allocated"], "0.00")
        self.assertEqual(fb["total_funded"], "40000.00")
        self.assertEqual(sum(D(l["allocated"]) for l in fb["lines"]), D(fb["total_funded"]))
        # loan outstanding is 33000; 25000/30000 of it is attributable to this contract
        self.assertEqual(by["company_loan"]["still_to_repay"], "27500.00")

    def test_cannot_allocate_same_money_twice(self):
        owner = fin.record_funding(source=FundingSource.OWNER_INVESTMENT, amount="1000", date=TODAY, account=self.bank)
        services.allocate_funding(self.c, amount="700", date=TODAY, funding=owner)
        c2 = contract(customer("Second Customer", "private"))
        with self.assertRaises(services.ContractError):
            services.allocate_funding(c2, amount="400", date=TODAY, funding=owner)
        owner.refresh_from_db()
        self.assertEqual(owner.amount_remaining, D("300.00"))
        loan = fin.create_loan(lender="L", loan_type="personal", principal="500", date_received=TODAY,
                               receiving_account=self.bank)
        services.allocate_funding(self.c, amount="400", date=TODAY, loan=loan)
        with self.assertRaises(services.ContractError):
            services.allocate_funding(c2, amount="200", date=TODAY, loan=loan)

    def test_release_frees_the_money_and_needs_a_reason(self):
        owner = fin.record_funding(source=FundingSource.OWNER_INVESTMENT, amount="1000", date=TODAY, account=self.bank)
        a = services.allocate_funding(self.c, amount="600", date=TODAY, funding=owner)
        with self.assertRaises(services.ContractError):
            services.release_allocation(a, reason=" ")
        services.release_allocation(a, reason="Wrong contract")
        owner.refresh_from_db()
        self.assertEqual(owner.amount_remaining, D("1000.00"))
        self.assertEqual(services.funding_breakdown(self.c)["total_funded"], "0.00")

    def test_allocation_posts_no_cash_movement(self):
        owner = fin.record_funding(source=FundingSource.OWNER_INVESTMENT, amount="1000", date=TODAY, account=self.bank)
        before = fin.account_balance(self.bank)
        services.allocate_funding(self.c, amount="600", date=TODAY, funding=owner)
        self.assertEqual(fin.account_balance(self.bank), before)

    def test_must_pick_exactly_one_source(self):
        with self.assertRaises(services.ContractError):
            services.allocate_funding(self.c, amount="1", date=TODAY)


@override_settings(OWNER_EMAILS=["owner@x.com"])
class Api(TestCase):
    def setUp(self):
        self.c = APIClient()
        self.c.force_authenticate(user=SupabaseUser({"sub": "u1", "email": "owner@x.com"}))

    def test_non_owner_blocked(self):
        other = APIClient()
        other.force_authenticate(user=SupabaseUser({"sub": "u2", "email": "x@y.com"}))
        self.assertEqual(other.get("/api/contracts/").status_code, 403)

    def test_end_to_end(self):
        cust = self.c.post("/api/customers/", {"name": "Demo MMDA (fictional)", "category": "mmda"}, format="json")
        self.assertEqual(cust.status_code, 201, cust.content)
        r = self.c.post("/api/contracts/", {"customer": cust.json()["id"], "title": "Demo supply",
                                            "contract_date": "2026-11-30", "contract_value": "1000"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        cid = r.json()["id"]
        self.assertEqual(r.json()["category"], "mmda")
        dup = self.c.post("/api/contracts/", {"customer": cust.json()["id"], "title": "x", "contract_date": "2026-11-30",
                                              "reference": r.json()["reference"]}, format="json")
        self.assertEqual(dup.status_code, 400)  # duplicate reference is a clean 400, not a 500
        self.assertEqual(self.c.post(f"/api/contracts/{cid}/status/", {"status": "active"}, format="json").status_code, 400)
        it = self.c.post(f"/api/contracts/{cid}/items/", {"description": "Laptop", "quantity_required": "2",
                                                          "unit_selling_price": "500", "estimated_unit_cost": "400"}, format="json")
        self.assertEqual(it.status_code, 201, it.content)
        self.assertEqual(it.json()["total_selling"], "1000.00")
        self.assertEqual(self.c.post(f"/api/contracts/{cid}/status/", {"status": "active"}, format="json").status_code, 200)
        s = self.c.get(f"/api/contracts/{cid}/summary/").json()
        self.assertTrue(s["value_matches_items"])
        self.assertEqual(self.c.delete(f"/api/contracts/{cid}/").status_code, 405)
