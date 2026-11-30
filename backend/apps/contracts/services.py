from decimal import Decimal

from django.db import transaction
from django.db.models import Max, Sum
from django.utils import timezone

from apps.core import audit
from apps.finance import services as fin
from apps.finance.models import FundingContribution, FundingSource, Loan, LoanStatus
from apps.finance.services import FinanceError, money

from .models import STATUS_TRANSITIONS, Contract, ContractFundingAllocation, ContractStatus

ZERO = Decimal("0.00")


class ContractError(FinanceError):
    """Business-rule violation in the contracts domain (HTTP 400)."""


def next_reference(year: int) -> str:
    prefix = f"SME-{year}-"
    last = Contract.objects.filter(reference__startswith=prefix).aggregate(m=Max("reference"))["m"]
    n = int(last.rsplit("-", 1)[1]) + 1 if last and last.rsplit("-", 1)[1].isdigit() else 1
    return f"{prefix}{n:03d}"


@transaction.atomic
def create_contract(*, actor="", **fields) -> Contract:
    if not fields.get("reference"):
        fields["reference"] = next_reference(fields["contract_date"].year)
    fields["contract_value"] = money(fields.get("contract_value", 0))
    c = Contract.objects.create(**fields)
    audit.log(actor, "contract.created", "Contract", c.pk, after=dict(reference=c.reference, value=str(c.contract_value)))
    return c


def require_editable(contract: Contract):
    if contract.status in (ContractStatus.COMPLETED, ContractStatus.CANCELLED):
        raise ContractError(f"Contract {contract.reference} is {contract.status} and can no longer be changed.")


@transaction.atomic
def change_status(contract: Contract, new_status: str, *, actor="", reason=""):
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    if new_status not in STATUS_TRANSITIONS.get(contract.status, set()):
        raise ContractError(f"Cannot change a {contract.status} contract to {new_status}.")
    if new_status == ContractStatus.ACTIVE and not contract.items.exists():
        raise ContractError("Add at least one product line before activating the contract.")
    if new_status == ContractStatus.CANCELLED and not reason.strip():
        raise ContractError("A reason is required to cancel a contract.")
    old = contract.status
    contract.status = new_status
    contract.save(update_fields=["status", "updated_at"])
    audit.log(actor, "contract.status_changed", "Contract", contract.pk,
              before=dict(status=old), after=dict(status=new_status), reason=reason)
    return contract


# ----------------------------------------------------------- funding allocation

def loan_allocated(loan: Loan) -> Decimal:
    return ContractFundingAllocation.objects.filter(loan=loan, released=False).aggregate(
        t=Sum("amount"))["t"] or ZERO


@transaction.atomic
def allocate_funding(contract: Contract, *, amount, date, funding=None, loan=None, notes="", actor=""):
    """Allocate existing funding or a loan to a contract. Caps prevent counting the same money twice."""
    if (funding is None) == (loan is None):
        raise ContractError("Choose exactly one source: a funding contribution or a loan.")
    require_editable(contract)
    amount = money(amount)
    if amount <= 0:
        raise ContractError("Allocation must be greater than zero.")
    if funding is not None:
        funding = FundingContribution.objects.select_for_update().get(pk=funding.pk)
        if amount > funding.amount_remaining:
            raise ContractError(f"Only {funding.amount_remaining} of this funding is still unallocated.")
        funding.amount_used += amount
        funding.save(update_fields=["amount_used", "updated_at"])
    else:
        loan = Loan.objects.select_for_update().get(pk=loan.pk)
        if loan.status != LoanStatus.ACTIVE:
            raise ContractError("This loan is settled.")
        free = loan.principal - loan_allocated(loan)
        if amount > free:
            raise ContractError(f"Only {free} of this loan is still unallocated.")
    a = ContractFundingAllocation.objects.create(contract=contract, funding=funding, loan=loan, amount=amount,
                                                 date=date, notes=notes)
    audit.log(actor, "funding.allocated", "ContractFundingAllocation", a.pk,
              after=dict(contract=contract.reference, amount=str(amount),
                         source=f"funding:{funding.pk}" if funding else f"loan:{loan.pk}"))
    return a


@transaction.atomic
def release_allocation(a: ContractFundingAllocation, *, reason: str, actor=""):
    a = ContractFundingAllocation.objects.select_for_update().get(pk=a.pk)
    if a.released:
        raise ContractError("Allocation is already released.")
    if not reason.strip():
        raise ContractError("A reason is required to release an allocation.")
    if a.funding_id:
        f = FundingContribution.objects.select_for_update().get(pk=a.funding_id)
        f.amount_used -= a.amount
        f.save(update_fields=["amount_used", "updated_at"])
    a.released, a.released_reason = True, reason
    a.save(update_fields=["released", "released_reason", "updated_at"])
    audit.log(actor, "funding.allocation_released", "ContractFundingAllocation", a.pk, reason=reason)
    return a


# ----------------------------------------------------------- summaries

def _share(outstanding: Decimal, part: Decimal, whole: Decimal) -> Decimal:
    return money(outstanding * part / whole) if whole else ZERO


def funding_breakdown(contract: Contract) -> dict:
    """How the contract was financed, by source, with each source's repayable share.

    A source can fund several contracts, so the amount still to repay is shown as the
    allocated proportion of that source's outstanding balance (explained in `derivation`).
    """
    labels = {
        "owner_investment": "Owner's own money invested",
        "owner_advance": "Owner's personal money advanced temporarily",
        "retained_profit": "Retained profits from earlier contracts",
        "personal_loan": "Personal loan taken to finance business",
        "company_loan": "Company loan",
    }
    totals = {k: [ZERO, ZERO] for k in labels}  # [allocated, still to repay]
    for a in contract.funding_allocations.filter(released=False).select_related("funding", "loan"):
        if a.funding_id:
            key, repay = a.funding.source, _share(fin.advance_outstanding(a.funding), a.amount, a.funding.amount)
        else:
            key = "personal_loan" if a.loan.loan_type == "personal" else "company_loan"
            repay = _share(fin.loan_outstanding(a.loan), a.amount, a.loan.principal)
        totals[key][0] += a.amount
        totals[key][1] += repay
    lines = [dict(source=k, label=labels[k], allocated=str(v[0]), still_to_repay=str(v[1])) for k, v in totals.items()]
    total = sum((v[0] for v in totals.values()), ZERO)
    return {
        "lines": lines,
        "total_funded": str(total),
        "total_still_to_repay": str(sum((v[1] for v in totals.values()), ZERO)),
        "supplier_credit": {"allocated": "0.00", "note": "Supplier credit is recorded with procurement (Phase 3)."},
        "derivation": "Sum of active allocations. Repayable share = allocation / source total x source's outstanding balance.",
    }


def contract_summary(contract: Contract) -> dict:
    """Basic Phase 2 summary. Everything here is ESTIMATED; actual costs, invoices and profit arrive in Phases 3-4."""
    items = list(contract.items.all())
    selling = sum((i.total_selling for i in items), ZERO)
    est_cost = sum((i.estimated_total_cost for i in items), ZERO)
    gross = selling - est_cost
    return {
        "reference": contract.reference, "status": contract.status, "currency": contract.currency,
        "customer": contract.customer.name, "customer_category": contract.customer.category,
        "contract_value": str(contract.contract_value),
        "items_selling_total": str(selling),
        "value_matches_items": contract.contract_value == selling,
        "estimated_procurement_cost": str(est_cost),
        "estimated_gross_profit": str(gross),
        "estimated_gross_margin_pct": str(money(gross / selling * 100)) if selling else None,
        "basis": "ESTIMATE from budgeted costs and selling prices. Not realised profit; tax is not included.",
        "item_count": len(items),
        "funding": funding_breakdown(contract),
    }
