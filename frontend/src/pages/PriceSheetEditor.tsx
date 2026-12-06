import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, download, ghs } from "../lib/api";
import { SearchBox, btn, has, input } from "../components/ui";

type Item = { brand: string; product: number | null; supplier_ref: number | null; item: string; quantity: string; unit: string; supplier: string; phone: string;
  buying_price: string | null; bulk_buying_override: string | null; director_price: string | null; selling_price: string | null };
type Sheet = { id: number; title: string; customer: string; date: string | null; transport: string; vat_rate: string; withholding_rate: string;
  notes: string; items: Item[]; totals: Record<string, string> };

const blank = (): Item => ({ brand: "", product: null, supplier_ref: null, item: "", quantity: "1", unit: "", supplier: "", phone: "", buying_price: null, bulk_buying_override: null, director_price: null, selling_price: null });
const N = (v: string | null) => (v === null || v === "" ? null : Number(v));
const mul = (q: string, p: string | null) => (N(p) === null ? null : Number(q) * Number(p));
type Prod = { id: number; name: string; brand: string; description: string; unit: string };
type Sup = { id: number; name: string; phone: string };
const cell = "border border-slate-300 rounded px-1.5 py-1 text-sm bg-white w-full";

export default function PriceSheetEditor({ sheetId, onSaved }: { sheetId?: string; onSaved?: () => void } = {}) {
  const params = useParams();
  const id = sheetId ?? params.id;
  const embedded = !!sheetId;
  const nav = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["sheet", id], queryFn: () => api<Sheet>(`/price-sheets/${id}/`) });
  const products = useQuery({ queryKey: ["master", "products"], queryFn: () => api<Prod[]>("/master/products/") });
  const suppliers = useQuery({ queryKey: ["master", "suppliers"], queryFn: () => api<Sup[]>("/master/suppliers/") });
  const market = useQuery({ queryKey: ["market-prices"], queryFn: () => api<{ rows: { product_id: number; average: string | null; min: string | null; max: string | null; count: number }[] }>("/market-prices/") });
  const mrow = (it: { product: number | null }) => market.data?.rows.find((r) => r.product_id === it.product);
  const avgOf = (it: { product: number | null }) => mrow(it)?.average ?? null;
  const range = (it: { product: number | null }) => { const r = mrow(it); return r && r.count > 1 && r.min !== r.max ? `${ghs(r.min!)} – ${ghs(r.max!)}` : ""; };
  const [s, setS] = useState<Sheet | null>(null);
  const [saved, setSaved] = useState(true);
  const [fq, setFq] = useState("");
  useEffect(() => { if (q.data) { setS(q.data); setSaved(true); } }, [q.data]);

  const save = useMutation({
    mutationFn: (d: Sheet) => api<Sheet>(`/price-sheets/${id}/`, { method: "PUT", body: JSON.stringify({ ...d, date: d.date || null,
      items: d.items.map((i) => ({ ...i, buying_price: N(i.buying_price), bulk_buying_override: N(i.bulk_buying_override), director_price: N(i.director_price), selling_price: N(i.selling_price) })) }) }),
    onSuccess: (d) => { setS(d); setSaved(true); qc.setQueryData(["sheet", id], d); qc.invalidateQueries({ queryKey: ["sheets"] }); onSaved?.(); },
  });
  const del = useMutation({ mutationFn: () => api(`/price-sheets/${id}/`, { method: "DELETE" }).catch(() => null), onSuccess: () => { qc.invalidateQueries({ queryKey: ["sheets"] }); nav("/"); } });
  if (!s) return <p className="text-sm text-slate-500">Loading…</p>;

  const hide = (i: Item) => !!fq.trim() && !has(fq, i.item, i.brand, i.supplier);
  const edit = (patch: Partial<Sheet>) => { setS({ ...s, ...patch }); setSaved(false); };
  const setItem = (i: number, patch: Partial<Item>) => edit({ items: s.items.map((it, k) => (k === i ? { ...it, ...patch } : it)) });

  // live totals, same formulas as the Excel sheet
  const sum = (f: (i: Item) => number | null) => s.items.reduce((t, i) => t + (f(i) ?? 0), 0);
  const bulk = (i: Item) => (N(i.bulk_buying_override) !== null ? Number(i.bulk_buying_override) : mul(i.quantity, i.buying_price));
  const buy = sum(bulk) + Number(s.transport || 0);
  const dir = sum((i) => mul(i.quantity, i.director_price));
  const sale = sum((i) => mul(i.quantity, i.selling_price));
  const vat = (sale * Number(s.vat_rate)) / 100, wht = (sale * Number(s.withholding_rate)) / 100, remaining = sale - wht;
  const row = (l: string, v: number, b = false) => <div className={`flex justify-between gap-6 ${b ? "font-semibold" : ""}`}><span>{l}</span><span>{ghs(v)}</span></div>;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        {embedded ? <h2 className="font-semibold text-navy-900">Price sheet</h2> : <Link to="/" className="text-sm text-link">← All sheets</Link>}
        <div className="flex gap-2 items-center">
          <span className="text-xs text-slate-500">{saved ? "Saved" : "Unsaved changes"}</span>
          <button className="border rounded px-3 py-2 text-sm" onClick={() => download(`/price-sheets/${id}/export/`, `price-sheet-${id}.xlsx`)}>Download Excel</button>
          <button className={btn} disabled={saved || save.isPending} onClick={() => save.mutate(s)}>Save</button>
        </div>
      </div>
      {save.error && <p className="text-sm text-red-600">{String(save.error)}</p>}
      {!embedded && <input className={input + " text-lg font-semibold"} value={s.title} onChange={(e) => edit({ title: e.target.value })} />}
      <div className="grid gap-3 sm:grid-cols-4 text-sm">
        <label>VAT %<input type="number" step="0.001" className={input} value={s.vat_rate} onChange={(e) => edit({ vat_rate: e.target.value })} /></label>
        <label>Withholding %<input type="number" step="0.001" className={input} value={s.withholding_rate} onChange={(e) => edit({ withholding_rate: e.target.value })} /></label>
      </div>

      <div className="flex items-center gap-3"><SearchBox value={fq} onChange={setFq} placeholder="Find an item, brand or supplier" />{fq.trim() && <span className="text-xs text-slate-500">{s.items.filter((i) => !hide(i)).length} of {s.items.length} items</span>}</div>
      <div className="hidden lg:block overflow-x-auto bg-white border rounded-lg scroll-hint">
        <table data-grid className="text-sm min-w-[1500px]">
          <thead><tr>
            <th className="p-1.5">S/N</th><th>ITEM</th><th>BRAND</th><th>QTY</th><th>UNIT</th>
            <th>AVG MARKET PRICE</th><th>COMPANY BOUGHT FROM</th><th>PHONE</th><th>BUYING UNIT</th><th>BULK BUYING</th><th>BUYING UNIT (DIRECTOR)</th><th>BULK (DIRECTOR)</th><th>SELLING UNIT</th><th>BULK SALE</th><th></th></tr></thead>
          <tbody>{s.items.map((it, i) => (
            <tr key={i} className={`align-top ${hide(it) ? "hidden" : ""}`}>
              <td className="p-1.5">{i + 1}</td>
              <td className="min-w-80">
                <select className={cell + " mb-1"} value={it.product ?? ""} onChange={(e) => { const p = products.data?.find((x) => x.id === Number(e.target.value));
                  setItem(i, p ? { product: p.id, brand: p.brand, item: `${p.unit ? p.unit + ": " : ""}${p.description || p.name}`, unit: p.unit || it.unit } : { product: null }); }}>
                  <option value="">Choose a product…</option>{products.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
                <textarea rows={Math.min(6, Math.max(2, Math.ceil(it.item.length / 40)))} className={cell} value={it.item} onChange={(e) => setItem(i, { item: e.target.value })} /></td>
              <td className="min-w-32"><input className={cell} value={it.brand} onChange={(e) => setItem(i, { brand: e.target.value })} /></td>
              <td className="min-w-20"><input type="number" min="0" step="1" inputMode="numeric" className={cell} value={it.quantity} onChange={(e) => setItem(i, { quantity: e.target.value.replace(/\D/g, "") })} /></td>
              <td className="min-w-24"><input className={cell} value={it.unit} onChange={(e) => setItem(i, { unit: e.target.value })} /></td>
              <td className="px-2 min-w-28 whitespace-nowrap" title="Average of the supplier prices on the Market Prices tab">{avgOf(it) === null ? "-" : ghs(avgOf(it)!)}{range(it) && <div className="text-[10px] text-slate-500">{range(it)}</div>}</td>
              <td className="min-w-48"><select className={cell} value={it.supplier_ref ?? ""} onChange={(e) => { const p = suppliers.data?.find((x) => x.id === Number(e.target.value));
                setItem(i, p ? { supplier_ref: p.id, supplier: p.name, phone: p.phone } : { supplier_ref: null, supplier: "", phone: "" }); }}>
                <option value="">Choose supplier…</option>{suppliers.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></td>
              <td className="min-w-36 px-2 whitespace-nowrap">{it.phone}</td>
              <td className="min-w-32"><input type="number" step="0.01" className={cell} value={it.buying_price ?? ""} onChange={(e) => setItem(i, { buying_price: e.target.value || null })} /></td>
              <td className="min-w-32"><input type="number" step="0.01" className={cell} title="Calculated as qty × unit price. Type a value to override (e.g. net of transport); clear to go back."
                placeholder={mul(it.quantity, it.buying_price)?.toFixed(2) ?? ""} value={it.bulk_buying_override ?? ""} onChange={(e) => setItem(i, { bulk_buying_override: e.target.value || null })} /></td>
              <td className="min-w-32"><input type="number" step="0.01" className={cell} value={it.director_price ?? ""} onChange={(e) => setItem(i, { director_price: e.target.value || null })} /></td>
              <td className="px-2 min-w-28 whitespace-nowrap">{mul(it.quantity, it.director_price) === null ? "" : ghs(mul(it.quantity, it.director_price)!)}</td>
              <td className="min-w-32"><input type="number" step="0.01" className={cell} value={it.selling_price ?? ""} onChange={(e) => setItem(i, { selling_price: e.target.value || null })} /></td>
              <td className="px-2 min-w-28 whitespace-nowrap">{mul(it.quantity, it.selling_price) === null ? "" : ghs(mul(it.quantity, it.selling_price)!)}</td>
              <td><button className="text-red-600 px-2" title="Remove row" onClick={() => edit({ items: s.items.filter((_, k) => k !== i) })}>✕</button></td>
            </tr>))}
            <tr className="border-t"><td /><td className="p-1.5 font-medium">TRANSPORT &amp; ANCILLIARY</td><td colSpan={7} />
              <td className="min-w-32"><input type="number" step="0.01" className={cell} value={s.transport} onChange={(e) => edit({ transport: e.target.value })} /></td><td colSpan={5} /></tr>
          </tbody>
        </table>
      </div>
      <div className="lg:hidden grid gap-3 sm:grid-cols-2 items-start">
        {s.items.map((it, i) => { const b = mul(it.quantity, it.buying_price), d = mul(it.quantity, it.director_price), sl = mul(it.quantity, it.selling_price); const a = avgOf(it);
          const f = (l: string, el: ReactNode) => <label className="block text-[11px] font-bold uppercase tracking-wide text-slate-500">{l}<div className="mt-1 font-normal normal-case text-sm">{el}</div></label>;
          return (
          <div key={i} className={`bg-white border border-slate-300 border-l-4 border-l-accent rounded-lg overflow-hidden shadow-sm ${hide(it) ? "hidden" : ""}`}>
            <div className="flex items-center justify-between bg-slate-100 px-3 py-2"><span className="font-semibold text-navy-900">#{i + 1} {it.brand}</span>
              <button className="text-red-600 text-sm" onClick={() => edit({ items: s.items.filter((_, k) => k !== i) })}>Remove ✕</button></div>
            <div className="p-3 space-y-3">
              {f("Product", <select className={cell} value={it.product ?? ""} onChange={(e) => { const p = products.data?.find((x) => x.id === Number(e.target.value));
                setItem(i, p ? { product: p.id, brand: p.brand, item: `${p.unit ? p.unit + ": " : ""}${p.description || p.name}`, unit: p.unit || it.unit } : { product: null }); }}>
                <option value="">Choose a product…</option>{products.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>)}
              {f("Description", <textarea rows={2} className={cell} value={it.item} onChange={(e) => setItem(i, { item: e.target.value })} />)}
              <div className="grid grid-cols-3 gap-2">
                {f("Brand", <input className={cell} value={it.brand} onChange={(e) => setItem(i, { brand: e.target.value })} />)}
                {f("Qty", <input type="number" min="0" step="1" inputMode="numeric" className={cell} value={it.quantity} onChange={(e) => setItem(i, { quantity: e.target.value.replace(/\D/g, "") })} />)}
                {f("Unit", <input className={cell} value={it.unit} onChange={(e) => setItem(i, { unit: e.target.value })} />)}
              </div>
              <div className="flex justify-between text-sm border-t border-dashed pt-2"><span className="text-xs font-bold uppercase text-slate-500">Avg market price</span><b>{a === null ? "-" : ghs(a)}</b></div>
              {range(it) && <div className="text-xs text-slate-500 text-right -mt-2">Range {range(it)}</div>}
              {f("Bought from", <select className={cell} value={it.supplier_ref ?? ""} onChange={(e) => { const p = suppliers.data?.find((x) => x.id === Number(e.target.value));
                setItem(i, p ? { supplier_ref: p.id, supplier: p.name, phone: p.phone } : { supplier_ref: null, supplier: "", phone: "" }); }}>
                <option value="">Choose supplier…</option>{suppliers.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>)}
              {it.phone && <div className="text-xs text-slate-500">☎ {it.phone}</div>}
              <div className="grid grid-cols-2 gap-2 border-t border-dashed pt-3">
                {f("Buying unit", <input type="number" step="0.01" className={cell} value={it.buying_price ?? ""} onChange={(e) => setItem(i, { buying_price: e.target.value || null })} />)}
                {f("Bulk buying", <input type="number" step="0.01" className={cell} placeholder={b?.toFixed(2) ?? ""} value={it.bulk_buying_override ?? ""} onChange={(e) => setItem(i, { bulk_buying_override: e.target.value || null })} />)}
                {f("Director unit", <input type="number" step="0.01" className={cell} value={it.director_price ?? ""} onChange={(e) => setItem(i, { director_price: e.target.value || null })} />)}
                {f("Selling unit", <input type="number" step="0.01" className={cell} value={it.selling_price ?? ""} onChange={(e) => setItem(i, { selling_price: e.target.value || null })} />)}
              </div>
              <div className="grid grid-cols-3 text-center text-xs bg-slate-50 rounded border divide-x">
                <div className="p-2"><div className="text-slate-500 font-bold uppercase">Buying</div><b className="text-sm">{bulk(it) === null ? "-" : ghs(bulk(it)!)}</b></div>
                <div className="p-2"><div className="text-slate-500 font-bold uppercase">Director</div><b className="text-sm">{d === null ? "-" : ghs(d)}</b></div>
                <div className="p-2"><div className="text-slate-500 font-bold uppercase">Sale</div><b className="text-sm">{sl === null ? "-" : ghs(sl)}</b></div>
              </div>
            </div></div>); })}
        <label className="block bg-white border rounded-lg p-3 text-[11px] font-bold uppercase tracking-wide text-slate-500">Transport &amp; ancilliary
          <input type="number" step="0.01" className={cell + " mt-1 text-sm font-normal"} value={s.transport} onChange={(e) => edit({ transport: e.target.value })} /></label>
      </div>
      <div className="flex gap-2">
        <button className="border rounded px-3 py-2 text-sm bg-white" onClick={() => edit({ items: [...s.items, blank()] })}>+ Add item</button>
      </div>

      <div className="grid gap-6 sm:grid-cols-2 bg-white border rounded-lg p-4 text-sm">
        <div className="space-y-1">{row("TOTAL buying (incl. transport)", buy)}{row("TOTAL (to Director)", dir)}{row("TOTAL sale", sale)}
          {row("PROFIT (Director total − buying)", dir - buy, true)}{row("SHARED TO DEPARTMENTS (remaining − Director total)", remaining - dir, true)}</div>
        <div className="space-y-1">{row(`VAT (${s.vat_rate}%)`, vat)}{row("NET TOTAL (sale + VAT)", sale + vat, true)}{row(`WITHHOLDINGS (${s.withholding_rate}%)`, wht)}{row("REMAINING (sale − withholding)", remaining)}{row("EXPECTED PAYMENT (sale + VAT − withholding)", sale + vat - wht, true)}</div>
      </div>
      <label className="block text-sm">Notes<textarea rows={2} className={input} value={s.notes} onChange={(e) => edit({ notes: e.target.value })} /></label>
      {!embedded && <button className="text-sm text-red-600" onClick={() => window.confirm("Delete this price sheet?") && del.mutate()}>Delete this sheet</button>}
    </div>
  );
}
