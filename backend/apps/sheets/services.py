"""Calculations mirror the Excel formulas exactly. Nothing is stored that can be derived."""
from decimal import Decimal as D, ROUND_HALF_UP
from datetime import date

from django.db import transaction

from .models import PriceSheet, SheetItem, Store, SupplyContract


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


def item_row(i: SheetItem) -> dict:
    prices = [num(p) for p in (i.store_prices or [])]
    have = [p for p in prices if p is not None]
    q = i.quantity
    f = lambda a, b: m(q * b) if b is not None else None  # noqa: E731
    bulk = bulk_buying(i)
    return {"avg_price": str(m(sum(have) / len(have))) if have else None,
            "bulk_buying": str(bulk) if bulk is not None else None,
            "director_bulk": str(f(q, i.director_price)) if i.director_price is not None else None,
            "bulk_sale": str(f(q, i.selling_price)) if i.selling_price is not None else None}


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
            "shared_to_departments": str(remaining - director)}  # REMAINING - Director total


@transaction.atomic
def save_sheet(data: dict, sheet: PriceSheet | None = None) -> PriceSheet:
    items = data.pop("items", [])
    if sheet is None:
        sheet = PriceSheet.objects.create(**data)
    else:
        for k, v in data.items():
            setattr(sheet, k, v)
        sheet.save()
        sheet.items.all().delete()  # working document: items are replaced as a set
    for n, it in enumerate(items, 1):
        SheetItem.objects.create(sheet=sheet, line_no=n, **it)
    sheet.refresh_from_db()  # normalise field types (e.g. defaults) exactly as stored
    return sheet


def import_xlsx(file) -> PriceSheet:
    """Read a sheet laid out like the owner's template (header row containing ITEM / QUANTITY / STORE n ...)."""
    import openpyxl
    ws = openpyxl.load_workbook(file).active
    hdr = next((r for r in range(1, 15) if str(ws.cell(r, 2).value or "").strip().upper() == "ITEM"), None)
    if hdr is None:
        raise ValueError("Could not find the header row (a cell reading ITEM in column B).")
    cols = {str(ws.cell(hdr, c).value or "").strip().upper(): c for c in range(1, ws.max_column + 1)}
    stores = [(k, c) for k, c in cols.items() if k.startswith("STORE")]
    get = lambda r, *names: next((ws.cell(r, cols[n]).value for n in names if n in cols), None)  # noqa: E731
    title = ws.cell(hdr - 1, 2).value or "Imported price sheet"
    items, transport, r = [], D("0"), hdr + 1
    while r <= ws.max_row:
        label = str(ws.cell(r, 2).value or "").strip()
        if label.upper().startswith("TRANSPORT"):
            transport = num(ws.cell(r, cols.get("BULK BUYING PRICE", 13)).value) or D("0")
            break
        if label.upper() in ("TOTAL", ""):
            if label:
                break
            r += 1
            continue
        items.append(dict(
            item=label, quantity=num(get(r, "QUANTITY")) or D("1"), unit=str(get(r, "UNIT") or ""),
            store_prices=[str(num(ws.cell(r, c).value)) if num(ws.cell(r, c).value) is not None else None for _, c in stores],
            supplier=str(get(r, "COMPANY BOUGHT FROM") or ""), phone=str(get(r, "PHONE NUMBER") or ""),
            buying_price=num(get(r, "BUYING UNIT PRICE")), director_price=num(get(r, "BUYING UNIT PRICE(TO DIRECTOR)")),
            selling_price=num(get(r, "ACTUAL SELLING UNIT PRICE")),
            bulk_buying_override=(num(get(r, "BULK BUYING PRICE")) if not str(get(r, "BULK BUYING PRICE") or "").startswith("=") else None)))
        r += 1
    return save_sheet(dict(title=str(title), store_labels=[k for k, _ in stores] or ["STORE 1"], transport=transport,
                           date=date.today(), items=items))


def export_xlsx(sheet: PriceSheet) -> bytes:
    """Rebuild the owner's sheet layout WITH live formulas so it keeps calculating in Excel."""
    import io
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    labels = list(sheet.store_labels)[:4] + [""] * (4 - len(sheet.store_labels))
    head = ["S/N", "ITEM", "QUANTITY", "UNIT"] + [l or f"STORE {i+1}" for i, l in enumerate(labels)] + [
        "avg UNIT PRICE", "COMPANY BOUGHT FROM", "PHONE NUMBER", "Buying UNIT PRICE", "BULK BUYING PRICE",
        "Buying UNIT PRICE(TO DIRECTOR)", "BULK BUYING PRICE(TO DIRECTOR)", "actual selling UNIT PRICE", "BULK SALE"]
    ws.merge_cells("B1:Q1")
    ws["B1"], ws["B1"].font, ws["B1"].alignment = sheet.title, Font(bold=True, size=14), Alignment(horizontal="center")
    bold, fill = Font(bold=True), PatternFill("solid", fgColor="DDE6F3")
    for c, h in enumerate(head, 1):
        cell = ws.cell(2, c, h)
        cell.font, cell.fill, cell.alignment = bold, fill, Alignment(wrap_text=True, vertical="center")
    items = list(sheet.items.all())
    r = 3
    for n, i in enumerate(items):
        sp = (i.store_prices or []) + [None] * 4
        ws.cell(r, 1, n + 1)
        ws.cell(r, 2, f"{i.item} ({i.brand})" if i.brand else i.item).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(r, 3, float(i.quantity)); ws.cell(r, 4, i.unit)
        for k in range(4):
            v = num(sp[k]); ws.cell(r, 5 + k, float(v) if v is not None else "-")
        ws.cell(r, 9, f"=IFERROR(AVERAGE(E{r}:H{r}),\"-\")")
        ws.cell(r, 10, i.supplier); ws.cell(r, 11, i.phone)
        for col, val in ((12, i.buying_price), (14, i.director_price), (16, i.selling_price)):
            if val is not None: ws.cell(r, col, float(val))
        ws.cell(r, 13, float(i.bulk_buying_override) if i.bulk_buying_override is not None else f"=C{r}*L{r}"); ws.cell(r, 15, f"=N{r}*C{r}"); ws.cell(r, 17, f"=C{r}*P{r}")
        r += 1
    last = max(r - 1, 3)
    ws.cell(r, 2, "TRANSPORT & ANCILLIARY"); ws.cell(r, 13, float(sheet.transport))
    t = r + 1
    ws.cell(t, 2, "TOTAL").font = bold
    ws.cell(t, 13, f"=SUM(M3:M{r})"); ws.cell(t, 15, f"=SUM(O3:O{last})"); ws.cell(t, 17, f"=SUM(Q3:Q{last})")
    ws.cell(t + 1, 16, "NET TOTAL"); ws.cell(t + 1, 17, f"=Q{t}+Q{t+2}")
    ws.cell(t + 2, 2, "PROFIT"); ws.cell(t + 2, 3, f"=O{t}-M{t}")
    ws.cell(t + 2, 16, f"VAT({D(str(sheet.vat_rate)).normalize():f}%)"); ws.cell(t + 2, 17, f"={sheet.vat_rate}%*Q{t}")
    ws.cell(t + 3, 2, "SHARED TO DEPARTMENTS"); ws.cell(t + 3, 3, f"=Q{t+4}-O{t}")
    ws.cell(t + 3, 16, f"WITHHOLDINGS({D(str(sheet.withholding_rate)).normalize():f}%)"); ws.cell(t + 3, 17, f"=Q{t}*{sheet.withholding_rate}%")
    ws.cell(t + 4, 16, "REMAINING"); ws.cell(t + 4, 17, f"=Q{t}-Q{t+3}")
    for row in ws.iter_rows(min_row=3, max_row=t + 4, min_col=5, max_col=17):
        for c in row:
            c.number_format = "#,##0.00"
    for col, w in zip("ABCDEFGHIJKLMNOPQ", [6, 60, 10, 11, 12, 12, 12, 12, 13, 20, 15, 13, 15, 17, 17, 15, 15]):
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
    """New contract + its (empty) price sheet. Market-price columns start from your active Stores."""
    data = dict(data)
    c = SupplyContract.objects.create(reference=next_reference((data.get("contract_date") or date.today()).year), **data)
    stores = list(Store.objects.filter(is_active=True).values_list("name", flat=True)[:5])
    PriceSheet.objects.create(contract=c, title=c.title, store_labels=stores or ["STORE 1", "STORE 2", "STORE 3", "STORE 4"])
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
    c.save()
    return c


def contract_summary(c: SupplyContract) -> dict:
    sheet = getattr(c, "sheet", None)
    if sheet is None:
        return {"items": 0, "sheet_id": None, "totals": None}
    return {"items": sheet.items.count(), "sheet_id": sheet.pk, "totals": totals(sheet)}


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
    contracts = []
    today = date.today()
    upcoming = []
    for c, when, sheet, t in rows:
        s = f(t, "total_sale")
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
        contracts.append(dict(id=c.id, reference=c.reference, title=c.title, customer=c.customer.name if c.customer else "", status=c.status,
                              sale=str(s), profit=str(f(t, "profit")),
                              margin=str(m_(f(t, "profit") / f(t, "total_director") * 100)) if f(t, "total_director") else None))
        if c.delivery_date and c.status in ("quoting", "purchased"):
            upcoming.append(dict(id=c.id, reference=c.reference, title=c.title, delivery_date=str(c.delivery_date),
                                 days=(c.delivery_date - today).days, sale=str(s)))
    top = lambda d, n=6: sorted(([k, dict((a, str(b)) for a, b in v.items())] for k, v in d.items()), key=lambda kv: -D(kv[1]["sale"]))[:n]  # noqa: E731
    paid_sale = by_status["paid"]["sale"]
    return {
        "range": {"from": str(date_from) if date_from else None, "to": str(date_to) if date_to else None},
        "kpis": {"contracts": len(rows), "sale": str(sale), "cost": str(cost), "profit": str(profit),
                 "margin_pct": str(m_(profit / sale * 100)) if sale else None,
                 "avg_contract": str(m_(sale / len(rows))) if rows else "0.00",
                 "paid": str(paid_sale), "outstanding": str(sale - paid_sale)},
        "by_status": {k: dict(count=v["count"], sale=str(v["sale"])) for k, v in by_status.items()},
        "monthly": [dict(month=k, **{a: str(b) if a != "count" else b for a, b in v.items()}) for k, v in sorted(monthly.items())],
        "top_customers": [dict(name=k, **v) for k, v in top(customers)],
        "top_products": [dict(name=k, **v) for k, v in top(products, 8)],
        "contracts": sorted(contracts, key=lambda r: -D(r["sale"])),
        "upcoming": sorted(upcoming, key=lambda r: r["days"])[:6],
    }


m_ = m  # short alias used above
