from datetime import date
from decimal import Decimal as D

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.authentication import SupabaseUser
from apps.core.models import AuditLog
from apps.finance import services
from apps.finance.models import (
    FinancialAccount, FinancialTransaction, FundingSource, OpeningItem,
)

TODAY = date(2026, 11, 29)


def mk(name, type_="bank", opening="0"):
    return FinancialAccount.objects.create(name=name, account_type=type_, opening_balance=D(opening))


class TransferAndBalances(TestCase):  # Scenario H
    def test_transfer_moves_money_without_income_or_expense(self):
        bank, cash = mk("GCB", "bank", "1000"), mk("Cash", "cash")
        services.transfer(from_account=bank, to_account=cash, amount="400", date=TODAY)
        self.assertEqual(services.account_balance(bank), D("600.00"))
        self.assertEqual(services.account_balance(cash), D("400.00"))
        cats = set(FinancialTransaction.objects.values_list("category__code", flat=True))
        self.assertEqual(cats, {"transfer"})
        self.assertEqual(D(services.financial_position()["available_cash"]), D("1000.00"))

    def test_cannot_overdraw_or_transfer_to_self(self):
        bank = mk("GCB", "bank", "100")
        with self.assertRaises(services.FinanceError):
            services.post_transaction(account=bank, direction="out", amount="150", category_code="expense", date=TODAY)
        with self.assertRaises(services.FinanceError):
            services.transfer(from_account=bank, to_account=bank, amount="10", date=TODAY)

    def test_amount_rounding_is_half_up_two_dp(self):
        self.assertEqual(services.money("10.005"), D("10.01"))


class ImmutabilityAndReversal(TestCase):
    def setUp(self):
        self.acc = mk("GCB", opening="500")
        self.txn = services.post_transaction(account=self.acc, direction="out", amount="100",
                                             category_code="expense", date=TODAY, actor="owner@x.com")

    def test_posted_transactions_cannot_be_deleted_or_edited(self):
        with self.assertRaises(ValueError):
            self.txn.delete()
        with self.assertRaises(ValueError):
            FinancialTransaction.objects.all().delete()
        self.txn.amount = D("1")
        with self.assertRaises(ValueError):
            self.txn.save()

    def test_reversal_needs_reason_and_restores_balance(self):
        with self.assertRaises(services.FinanceError):
            services.void_transaction(self.txn, reason="  ")
        services.void_transaction(self.txn, reason="Entered in error", actor="owner@x.com")
        self.assertEqual(services.account_balance(self.acc), D("500.00"))
        self.txn.refresh_from_db()
        self.assertEqual(self.txn.status, "reversed")
        self.assertTrue(AuditLog.objects.filter(action="transaction.reversed", reason="Entered in error").exists())
        with self.assertRaises(services.FinanceError):  # no double reversal
            services.void_transaction(self.txn, reason="again")

    def test_transfer_reverses_as_a_pair(self):
        cash = mk("Cash", "cash")
        out, _ = services.transfer(from_account=self.acc, to_account=cash, amount="50", date=TODAY)
        services.void_transaction(out, reason="wrong account")
        self.assertEqual(services.account_balance(cash), D("0.00"))

    def test_idempotency_key_prevents_duplicate_posting(self):
        a = services.post_transaction(account=self.acc, direction="in", amount="10", category_code="adjustment",
                                      date=TODAY, idempotency_key="k1")
        b = services.post_transaction(account=self.acc, direction="in", amount="10", category_code="adjustment",
                                      date=TODAY, idempotency_key="k1")
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(services.account_balance(self.acc), D("410.00"))


class Financing(TestCase):
    def test_loan_is_liability_not_income(self):  # PRD rules 9/10
        bank = mk("GCB")
        loan = services.create_loan(lender="ABC Bank", loan_type="company", principal="10000",
                                    interest_and_charges="1000", date_received=TODAY, receiving_account=bank)
        pos = services.financial_position()
        self.assertEqual(D(pos["available_cash"]), D("10000.00"))
        self.assertEqual(D(pos["liabilities"]["total"]), D("11000.00"))
        self.assertTrue(FinancialTransaction.objects.get().category.counts_as_income is False)
        services.repay_loan(loan, account=bank, amount="4000", date=TODAY)
        self.assertEqual(services.loan_outstanding(loan), D("7000.00"))
        with self.assertRaises(services.FinanceError):
            services.repay_loan(loan, account=bank, amount="9999", date=TODAY)

    def test_owner_advance_is_liability_and_investment_is_equity(self):
        bank = mk("GCB")
        services.record_funding(source=FundingSource.OWNER_INVESTMENT, amount="5000", date=TODAY, account=bank)
        adv = services.record_funding(source=FundingSource.OWNER_ADVANCE, amount="2000", date=TODAY, account=bank)
        pos = services.financial_position()
        self.assertEqual(D(pos["available_cash"]), D("7000.00"))
        self.assertEqual(D(pos["liabilities"]["total"]), D("2000.00"))
        self.assertEqual(D(pos["equity"]["total"]), D("5000.00"))
        services.repay_owner_advance(adv, account=bank, amount="500", date=TODAY)
        self.assertEqual(services.advance_outstanding(adv), D("1500.00"))

    def test_retained_profit_posts_no_cash(self):
        services.record_funding(source=FundingSource.RETAINED_PROFIT, amount="3000", date=TODAY)
        self.assertEqual(FinancialTransaction.objects.count(), 0)

    def test_position_reconciles_with_equity_lines(self):
        bank = mk("GCB", opening="1000")
        services.record_funding(source=FundingSource.OWNER_INVESTMENT, amount="500", date=TODAY, account=bank)
        services.owner_withdrawal(account=bank, amount="200", date=TODAY)
        OpeningItem.objects.create(kind="receivable", party="Demo Assembly", amount=D("800"))
        OpeningItem.objects.create(kind="supplier_payable", party="Demo Vendor", amount=D("300"))
        p = services.financial_position()
        self.assertEqual(D(p["assets"]["total"]) - D(p["liabilities"]["total"]), D(p["net_financial_position"]))
        self.assertEqual(sum(D(l["amount"]) for l in p["equity"]["lines"]), D(p["equity"]["total"]))
        self.assertEqual(sum(D(l["amount"]) for l in p["assets"]["lines"]), D(p["assets"]["total"]))


class OpeningPosition(TestCase):
    def test_approval_locks_opening_edits(self):
        services.approve_opening_position(as_of_date=TODAY, actor="owner@x.com")
        with self.assertRaises(services.FinanceError):
            services.require_opening_unlocked()
        with self.assertRaises(services.FinanceError):
            services.approve_opening_position(as_of_date=TODAY)


class StatementTests(TestCase):
    def test_running_balance(self):
        a = mk("GCB", opening="100")
        services.post_transaction(account=a, direction="in", amount="50", category_code="customer_receipt", date=date(2026, 11, 1))
        services.post_transaction(account=a, direction="out", amount="30", category_code="expense", date=date(2026, 11, 2))
        opening, rows, closing = services.account_statement(a)
        self.assertEqual((opening, closing), (D("100.00"), D("120.00")))
        self.assertEqual([b for _, b in rows], [D("150.00"), D("120.00")])


@override_settings(OWNER_EMAILS=["owner@x.com"])
class ApiPermissions(TestCase):
    def client_for(self, email):
        c = APIClient()
        if email:
            c.force_authenticate(user=SupabaseUser({"sub": "u1", "email": email}))
        return c

    def test_anonymous_and_non_owner_are_rejected(self):
        self.assertIn(self.client_for(None).get("/api/accounts/").status_code, (401, 403))
        self.assertEqual(self.client_for("intruder@x.com").get("/api/accounts/").status_code, 403)

    def test_owner_flow_over_http_and_no_delete(self):
        c = self.client_for("owner@x.com")
        r = c.post("/api/accounts/", {"name": "GCB", "account_type": "bank", "opening_balance": "100.00"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        acc = r.json()["id"]
        r = c.post("/api/transactions/", {"account": acc, "direction": "out", "amount": "500", "category_code": "expense",
                                          "date": "2026-11-29"}, format="json")
        self.assertEqual(r.status_code, 400)  # insufficient funds surfaces as 400, not 500
        self.assertEqual(c.delete(f"/api/accounts/{acc}/").status_code, 405)
        self.assertEqual(c.get("/api/financial-position/").status_code, 200)
