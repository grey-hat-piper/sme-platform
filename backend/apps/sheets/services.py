"""Calculations mirror the Excel formulas exactly. Nothing is stored that can be derived."""
from decimal import Decimal as D, ROUND_HALF_UP
from datetime import date

from django.db import transaction

from .models import MarketPrice, PriceSheet, SheetItem, SupplyContract


def m(v) -> D:
    return D(str(v)).quantize(D("0.01"), rounding=ROUND_HALF_UP)


def num(v):
    if v in (None, "", "-"):
        return None
    try:
        return D(str(v).replace(",", "").strip())
    except Exception:
        return None


def bulk_buying(i: SheetItem):
    """Typed override wins (the owner sometimes nets transport out of a line); otherwise quantity x buying price."""
    if i.bulk_buying_override is not None:
        return m(i.bulk_buying_override)
    return m(i.quantity * i.buying_price) if i.buying_price is not None else None


def market_averages(product_ids=None) -> dict:
    """product_id -> average of that product's prices across stores (the Market Prices tab figure)."""
    qs = MarketPrice.objects.all()
    if product_ids is not None:
        qs = qs.filter(product_id__in=list(product_ids))
    acc = {}
    for pid, price in qs.values_list("product_id", "price"):
        acc.setdefault(pid, []).append(price)
    return {pid: m(sum(v) / len(v)) for pid, v in acc.items()}


def item_row(i: SheetItem, averages: dict | None = None) -> dict:
    q = i.quantity
    f = lambda b: str(m(q * b)) if b is not None else None  # noqa: E731
    bulk = bulk_buying(i)
    avg = (averages or {}).get(i.product_id)
    return {"avg_price": str(avg) if avg is not None else None,
            "bulk_buying": str(bulk) if bulk is not None else None,
            "director_bulk": f(i.director_price), "bulk_sale": f(i.selling_price)}


def totals(sheet: PriceSheet) -> dict:
    items = list(sheet.items.all())
    z = D("0")
    buy = sum((bulk_buying(i) or z for i in items), z) + sheet.transport
    director = sum((m(i.quantity * i.director_price) for i in items if i.director_price is not None), z)
    sale = sum((m(i.quantity * i.selling_price) for i in items if i.selling_price is not None), z)
    vat = m(sale * sheet.vat_rate / 100)
    wht = m(sale * sheet.withholding_rate / 100)
    remaining = sale - wht
    return {"total_buying": str(buy), "total_director": str(director), "total_sale": str(sale),
            "profit": str(director - buy),                      # TOTAL(Director) - TOTAL(buying)
            "vat": str(vat), "net_total": str(sale + vat),      # NET TOTAL = sale + VAT
            "withholding": str(wht), "remaining": str(remaining),
            "expected_payment": str(sale + vat - wht),  # what the customer actually pays: sale + VAT - withholding
            "shared_to_departments": str(remaining - director)}  # REMAINING - Director total


@transaction.atomic
def save_sheet(data: dict, sheet: PriceSheet | None = None) -> PriceSheet:
    items = data.pop("items", None)  # None = leave the items alone (e.g. a partial update)
    if sheet is None:
        sheet = PriceSheet.objects.create(**data)
    else:
        for k, v in data.items():
            setattr(sheet, k, v)
        sheet.save()
    if items is not None:
        sheet.items.all().delete()  # working document: items are replaced as a set
        for n, it in enumerate(items, 1):
            SheetItem.objects.create(sheet=sheet, line_no=n, **it)
    sheet.refresh_from_db()  # normalise field types (e.g. defaults) exactly as stored
    return sheet


def export_xlsx(sheet: PriceSheet) -> bytes:
    """Excel copy of the sheet with live formulas. Market price = the product's average across stores."""
    import io
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    items = list(sheet.items.all())
    avgs = market_averages({i.product_id for i in items if i.product_id})
    head = ["S/N", "ITEM", "BRAND", "QUANTITY", "UNIT", "AVG MARKET PRICE", "COMPANY BOUGHT FROM", "PHONE NUMBER", "Buying UNIT PRICE",
            "BULK BUYING PRICE", "Buying UNIT PRICE(TO DIRECTOR)", "BULK BUYING PRICE(TO DIRECTOR)", "actual selling UNIT PRICE", "BULK SALE"]
    ws.merge_cells("B1:N1")
    ws["B1"], ws["B1"].font, ws["B1"].alignment = sheet.title, Font(bold=True, size=14), Alignment(horizontal="center")
    bold, fill = Font(bold=True), PatternFill("solid", fgColor="DDE6F3")
    for c, h in enumerate(head, 1):
        cell = ws.cell(2, c, h)
        cell.font, cell.fill, cell.alignment = bold, fill, Alignment(wrap_text=True, vertical="center")
    r = 3
    for n, i in enumerate(items):
        ws.cell(r, 1, n + 1)
        ws.cell(r, 2, i.item).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(r, 3, i.brand); ws.cell(r, 4, float(i.quantity)); ws.cell(r, 5, i.unit)
        ws.cell(r, 6, float(avgs[i.product_id]) if i.product_id in avgs else "-")
        ws.cell(r, 7, i.supplier); ws.cell(r, 8, i.phone)
        for col, val in ((9, i.buying_price), (11, i.director_price), (13, i.selling_price)):
            if val is not None:
                ws.cell(r, col, float(val))
        ws.cell(r, 10, float(i.bulk_buying_override) if i.bulk_buying_override is not None else f"=D{r}*I{r}")
        ws.cell(r, 12, f"=K{r}*D{r}"); ws.cell(r, 14, f"=D{r}*M{r}")
        r += 1
    last = max(r - 1, 3)
    ws.cell(r, 2, "TRANSPORT & ANCILLIARY"); ws.cell(r, 10, float(sheet.transport))
    t = r + 1
    ws.cell(t, 2, "TOTAL").font = bold
    ws.cell(t, 10, f"=SUM(J3:J{r})"); ws.cell(t, 12, f"=SUM(L3:L{last})"); ws.cell(t, 14, f"=SUM(N3:N{last})")
    vat, wht = D(str(sheet.vat_rate)).normalize(), D(str(sheet.withholding_rate)).normalize()
    ws.cell(t + 1, 13, "NET TOTAL"); ws.cell(t + 1, 14, f"=N{t}+N{t+2}")
    ws.cell(t + 2, 2, "PROFIT"); ws.cell(t + 2, 3, f"=L{t}-J{t}")
    ws.cell(t + 2, 13, f"VAT({vat:f}%)"); ws.cell(t + 2, 14, f"={sheet.vat_rate}%*N{t}")
    ws.cell(t + 3, 2, "SHARED TO DEPARTMENTS"); ws.cell(t + 3, 3, f"=N{t+4}-L{t}")
    ws.cell(t + 3, 13, f"WITHHOLDINGS({wht:f}%)"); ws.cell(t + 3, 14, f"=N{t}*{sheet.withholding_rate}%")
    ws.cell(t + 4, 13, "REMAINING"); ws.cell(t + 4, 14, f"=N{t}-N{t+3}")
    for row in ws.iter_rows(min_row=3, max_row=t + 4, min_col=6, max_col=14):
        for c in row:
            c.number_format = "#,##0.00"
    for col, w in zip("ABCDEFGHIJKLMN", [6, 60, 14, 10, 11, 14, 20, 15, 13, 15, 17, 17, 15, 15]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "C3"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


STAGES = ["quoting", "purchased", "delivered", "paid"]


def next_reference(year: int) -> str:
    prefix = f"SME-{year}-"
    n = 0
    for ref in SupplyContract.objects.filter(reference__startswith=prefix).values_list("reference", flat=True):
        tail = ref.rsplit("-", 1)[1]
        n = max(n, int(tail) if tail.isdigit() else 0)
    return f"{prefix}{n + 1:03d}"


@transaction.atomic
def create_contract(data: dict) -> SupplyContract:
    """New contract + its (empty) price sheet. """
    data = dict(data)
    c = SupplyContract.objects.create(reference=next_reference((data.get("contract_date") or date.today()).year), **data)
    PriceSheet.objects.create(contract=c, title=c.title)
    return c


def update_contract(c: SupplyContract, data: dict) -> SupplyContract:
    """Moving the status forward stamps the stage date (if you have not typed one)."""
    old = c.status
    for k, v in data.items():
        setattr(c, k, v)
    if c.status != old and c.status in STAGES[1:]:
        field = f"{c.status}_date"
        if getattr(c, field) is None:
            setattr(c, field, date.today())
    if c.status == old:  # a typed stage date moves the contract forward (never backwards)
        for stage in reversed(STAGES[1:]):
            if getattr(c, f"{stage}_date") and STAGES.index(stage) > STAGES.index(c.status):
                c.status = stage
                break
    c.save()
    return c


def contract_summary(c: SupplyContract) -> dict:
    sheet = getattr(c, "sheet", None)
    if sheet is None:
        return {"items": 0, "sheet_id": None, "totals": None}
    from .ledger import contract_position
    return {"items": sheet.items.count(), "sheet_id": sheet.pk, "totals": totals(sheet), "payment": contract_position(c)}


def dashboard(date_from=None, date_to=None) -> dict:
    """Sales picture across contracts. 'Sales' = total selling price (quantity x selling price) of each contract's sheet.
    A contract is placed in time by its contract date (or the day it was created)."""
    from collections import defaultdict

    cs = SupplyContract.objects.select_related("customer", "sheet").prefetch_related("sheet__items")
    rows = []
    for c in cs:
        when = c.contract_date or c.created_at.date()
        if (date_from and when < date_from) or (date_to and when > date_to):
            continue
        sheet = getattr(c, "sheet", None)
        t = totals(sheet) if sheet else None
        rows.append((c, when, sheet, t))
    z = D("0")
    f = lambda t, k: D(t[k]) if t else z  # noqa: E731
    sale = sum((f(t, "total_sale") for *_, t in rows), z)
    cost = sum((f(t, "total_buying") for *_, t in rows), z)
    profit = sum((f(t, "profit") for *_, t in rows), z)
    by_status = {s: dict(count=0, sale=z) for s in STAGES}
    monthly = defaultdict(lambda: dict(sale=z, cost=z, profit=z, count=0))
    customers = defaultdict(lambda: dict(sale=z, count=0))
    products = defaultdict(lambda: dict(sale=z, qty=z))
    suppliers = defaultdict(lambda: dict(spend=z, items=0))
    exp = vat_t = wht_t = collected = z
    awaiting = dict(count=0, amount=z)
    overdue_n = 0
    contracts = []
    today = date.today()
    upcoming = []
    for c, when, sheet, t in rows:
        s = f(t, "total_sale")
        e = f(t, "expected_payment")
        exp += e; vat_t += f(t, "vat"); wht_t += f(t, "withholding")
        if c.status == "paid":
            collected += e
        elif c.status == "delivered":
            awaiting["count"] += 1; awaiting["amount"] += e
        by_status[c.status]["count"] += 1
        by_status[c.status]["sale"] += s
        m = monthly[when.strftime("%Y-%m")]
        m["sale"] += s; m["cost"] += f(t, "total_buying"); m["profit"] += f(t, "profit"); m["count"] += 1
        cu = customers[c.customer.name if c.customer else "No customer"]
        cu["sale"] += s; cu["count"] += 1
        if sheet:
            for i in sheet.items.all():
                if i.selling_price is not None:
                    key = (i.product.name if i.product_id else i.item)[:60]
                    products[key]["sale"] += m_(i.quantity * i.selling_price)
                    products[key]["qty"] += i.quantity
                b = bulk_buying(i)
                if b is not None:
                    sp = suppliers[i.supplier or "Not set"]
                    sp["spend"] += b; sp["items"] += 1
        contracts.append(dict(id=c.id, reference=c.reference, title=c.title, customer=c.customer.name if c.customer else "", status=c.status,
                              sale=str(s), profit=str(f(t, "profit")),
                              margin=str(m_(f(t, "profit") / f(t, "total_director") * 100)) if f(t, "total_director") else None))
        if c.delivery_date and c.status in ("quoting", "purchased") and not c.delivered_date:
            overdue_n += (c.delivery_date < today)
            upcoming.append(dict(id=c.id, reference=c.reference, title=c.title, delivery_date=str(c.delivery_date),
                                 days=(c.delivery_date - today).days, sale=str(s)))
    top = lambda d, n=6: sorted(([k, dict((a, str(b)) for a, b in v.items())] for k, v in d.items()), key=lambda kv: -D(kv[1]["sale"]))[:n]  # noqa: E731
    paid_sale = by_status["paid"]["sale"]
    return {
        "range": {"from": str(date_from) if date_from else None, "to": str(date_to) if date_to else None},
        "kpis": {"contracts": len(rows), "sale": str(sale), "cost": str(cost), "profit": str(profit),
                 "margin_pct": str(m_(profit / sale * 100)) if sale else None,
                 "avg_contract": str(m_(sale / len(rows))) if rows else "0.00",
                 "paid": str(collected), "outstanding": str(exp - collected),
                 "expected": str(exp), "vat": str(vat_t), "withholding": str(wht_t),
                 "active": len(rows) - by_status["paid"]["count"], "overdue": overdue_n,
                 "awaiting_payment": dict(count=awaiting["count"], amount=str(awaiting["amount"])),
                 "cost_ratio_pct": str(m_(cost / sale * 100)) if sale else None},
        "by_status": {k: dict(count=v["count"], sale=str(v["sale"])) for k, v in by_status.items()},
        "monthly": [dict(month=k, **{a: str(b) if a != "count" else b for a, b in v.items()}) for k, v in sorted(monthly.items())],
        "top_customers": [dict(name=k, **v) for k, v in top(customers)],
        "top_suppliers": [dict(name=k, **v) for k, v in top({k: dict(sale=v["spend"], items=v["items"]) for k, v in suppliers.items()}, 6)],
        "top_products": [dict(name=k, **v) for k, v in top(products, 8)],
        "contracts": sorted(contracts, key=lambda r: -D(r["sale"])),
        "upcoming": sorted(upcoming, key=lambda r: r["days"])[:6],
    }


m_ = m  # short alias used above
