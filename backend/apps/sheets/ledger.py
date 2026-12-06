"""Accounts: balances, external funds (loans etc.) and cash flow. All totals are derived from transactions."""
from datetime import date, timedelta
from decimal import Decimal as D

from django.db import transaction as dbtx
from django.db.models import Sum

from .models import Account, Loan, Transaction
from .services import m


def _sum(qs) -> D:
    return qs.aggregate(t=Sum("amount"))["t"] or D("0")


def loan_figures(loan: Loan, today=None) -> dict:
    today = today or date.today()
    repaid = _sum(loan.transactions.filter(direction="out"))
    repayable = loan.kind != "capital"
    total = m(loan.principal * (1 + loan.interest_rate / 100)) if repayable else D("0.00")
    owing = max(total - repaid, D("0")) if repayable else D("0.00")
    status = "capital" if not repayable else "settled" if owing == 0 else "overdue" if loan.due_date and loan.due_date < today else "open"
    return dict(repaid=m(repaid), total_due=total, outstanding=m(owing), status=status,
                interest=m(total - loan.principal) if repayable else m(0), progress=float(repaid / total * 100) if total else 0.0)


@dbtx.atomic
def create_loan(data: dict) -> Loan:
    loan = Loan.objects.create(**data)
    if loan.account_id:  # the cash that came in shows up in the account
        Transaction.objects.create(account=loan.account, date=loan.date_taken, direction="in", amount=loan.principal,
                                   category="Loan received" if loan.kind != "capital" else "Capital", party=loan.lender, description=loan.purpose, loan=loan)
    return loan


def repay(loan: Loan, data: dict) -> Transaction:
    return Transaction.objects.create(loan=loan, direction="out", category="Loan repayment", party=loan.lender, **data)


def contract_position(c) -> dict:
    """Expected receipt (sale + VAT − withholding) vs money actually received."""
    from .services import totals
    sheet = getattr(c, "sheet", None)
    t = totals(sheet) if sheet else None
    expected = D(t["net_total"]) - D(t["withholding"]) if t else D("0")
    paid = _sum(Transaction.objects.filter(contract=c, direction="in"))
    return dict(expected=str(m(expected)), paid=str(m(paid)), balance=str(m(expected - paid)))


@dbtx.atomic
def record_contract_payment(c, data: dict) -> Transaction:
    from .services import update_contract
    t = Transaction.objects.create(contract=c, direction="in", category="Contract payment", party=c.customer.name if c.customer_id else "",
                                   **{**data, "description": data.get("description") or c.reference})
    pos = contract_position(c)
    if D(pos["expected"]) > 0 and D(pos["balance"]) <= 0 and c.status != "paid":
        update_contract(c, {"status": "paid", "paid_date": t.date})
    return t


def summary(today=None) -> dict:
    today = today or date.today()
    accounts = []
    for a in Account.objects.filter(is_active=True):
        tin, tout = _sum(a.transactions.filter(direction="in")), _sum(a.transactions.filter(direction="out"))
        accounts.append(dict(id=a.id, name=a.name, kind=a.kind, balance=m(a.opening_balance + tin - tout), money_in=m(tin), money_out=m(tout)))
    cash = sum((D(a["balance"]) for a in accounts), D("0"))
    loans = [(l, loan_figures(l, today)) for l in Loan.objects.all()]
    owed = sum((f["outstanding"] for _, f in loans), D("0"))
    received = sum((l.principal for l, _ in loans), D("0"))
    due = [dict(id=l.id, lender=l.lender, due_date=l.due_date.isoformat(), outstanding=str(f["outstanding"]), days=(l.due_date - today).days)
           for l, f in loans if f["outstanding"] > 0 and l.due_date and (l.due_date - today).days <= 30]
    due.sort(key=lambda x: x["days"])
    first = date(today.year, today.month, 1)
    months = []
    for k in range(5, -1, -1):
        y, mo = divmod(first.year * 12 + first.month - 1 - k, 12)
        start = date(y, mo + 1, 1)
        end = date(y + (mo == 11), (mo + 1) % 12 + 1, 1)
        qs = Transaction.objects.filter(date__gte=start, date__lt=end)
        months.append(dict(month=start.strftime("%Y-%m"), money_in=str(m(_sum(qs.filter(direction="in")))), money_out=str(m(_sum(qs.filter(direction="out"))))))
    spend: dict = {}
    for t in Transaction.objects.filter(direction="out", date__gte=today - timedelta(days=90)):
        spend[t.category or "Uncategorised"] = spend.get(t.category or "Uncategorised", D("0")) + t.amount
    return dict(
        kpis=dict(cash=str(m(cash)), owed=str(m(owed)), net=str(m(cash - owed)), received=str(m(received)), accounts=len(accounts)),
        accounts=[{**a, "balance": str(a["balance"]), "money_in": str(a["money_in"]), "money_out": str(a["money_out"])} for a in accounts],
        due_soon=due, monthly=months,
        spending=[dict(name=k, value=str(m(v))) for k, v in sorted(spend.items(), key=lambda kv: -kv[1])[:6]],
    )
