import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, download, ghs } from "../lib/api";
import { btn, input } from "../components/ui";

type Item = { product: number | null; supplier_ref: number | null; item: string; quantity: string; unit: string; store_prices: (string | null)[]; supplier: string; phone: string;
  buying_price: string | null; bulk_buying_override: string | null; director_price: string | null; selling_price: string | null };
type Sheet = { id: number; title: string; customer: string; date: string | null; store_labels: string[]; transport: string; vat_rate: string; withholding_rate: string;
  status: string; notes: string; items: Item[]; totals: Record<string, string> };

const blank = (n: number): Item => ({ product: null, supplier_ref: null, item: "", quantity: "1", unit: "", store_prices: Array(n).fill(null), supplier: "", phone: "", buying_price: null, bulk_buying_override: null, director_price: null, selling_price: null });
const N = (v: string | null) => (v === null || v === "" ? null : Number(v));
const mul = (q: string, p: string | null) => (N(p) === null ? null : Number(q) * Number(p));
type Prod = { id: number; name: string; description: string; unit: string };
type Sup = { id: number; name: string; phone: string };
const cell = "border px-1.5 py-1 text-sm bg-white w-full";

export default function PriceSheetEditor() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["sheet", id], queryFn: () => api<Sheet>(`/price-sheets/${id}/`) });
  const products = useQuery({ queryKey: ["master", "products"], queryFn: () => api<Prod[]>("/master/products/") });
  const suppliers = useQuery({ queryKey: ["master", "suppliers"], queryFn: () => api<Sup[]>("/master/suppliers/") });
  const stores = useQuery({ queryKey: ["master", "stores"], queryFn: () => api<{ id: number; name: string }[]>("/master/stores/") });
  const [s, setS] = useState<Sheet | null>(null);
  const [saved, setSaved] = useState(true);
  useEffect(() => { if (q.data) { setS(q.data); setSaved(true); } }, [q.data]);

  const save = useMutation({
    mutationFn: (d: Sheet) => api<Sheet>(`/price-sheets/${id}/`, { method: "PUT", body: JSON.stringify({ ...d, date: d.date || null,
      items: d.items.map((i) => ({ ...i, buying_price: N(i.buying_price), bulk_buying_override: N(i.bulk_buying_override), director_price: N(i.director_price), selling_price: N(i.selling_price) })) }) }),
    onSuccess: (d) => { setS(d); setSaved(true); qc.setQueryData(["sheet", id], d); qc.invalidateQueries({ queryKey: ["sheets"] }); },
  });
  const del = useMutation({ mutationFn: () => api(`/price-sheets/${id}/`, { method: "DELETE" }).catch(() => null), onSuccess: () => { qc.invalidateQueries({ queryKey: ["sheets"] }); nav("/"); } });
  if (!s) return <p className="text-sm text-slate-500">Loading…</p>;

  const edit = (patch: Partial<Sheet>) => { setS({ ...s, ...patch }); setSaved(false); };
  const setItem = (i: number, patch: Partial<Item>) => edit({ items: s.items.map((it, k) => (k === i ? { ...it, ...patch } : it)) });
  const setStore = (i: number, k: number, v: string) => setItem(i, { store_prices: s.items[i].store_prices.map((p, j) => (j === k ? v || null : p)) });
  const n = s.store_labels.length;

  // live totals, same formulas as the Excel sheet
  const sum = (f: (i: Item) => number | null) => s.items.reduce((t, i) => t + (f(i) ?? 0), 0);
  const bulk = (i: Item) => (N(i.bulk_buying_override) !== null ? Number(i.bulk_buying_override) : mul(i.quantity, i.buying_price));
  const buy = sum(bulk) + Number(s.transport || 0);
  const dir = sum((i) => mul(i.quantity, i.director_price));
  const sale = sum((i) => mul(i.quantity, i.selling_price));
  const vat = (sale * Number(s.vat_rate)) / 100, wht = (sale * Number(s.withholding_rate)) / 100, remaining = sale - wht;
  const avg = (i: Item) => { const v = i.store_prices.map(N).filter((x): x is number => x !== null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  const row = (l: string, v: number, b = false) => <div className={`flex justify-between gap-6 ${b ? "font-semibold" : ""}`}><span>{l}</span><span>{ghs(v)}</span></div>;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <Link to="/" className="text-sm text-accent">← All sheets</Link>
        <div className="flex gap-2 items-center">
          <span className="text-xs text-slate-500">{saved ? "Saved" : "Unsaved changes"}</span>
          <button className="border rounded px-3 py-2 text-sm" onClick={() => download(`/price-sheets/${id}/export/`, `price-sheet-${id}.xlsx`)}>Download Excel</button>
          <button className={btn} disabled={saved || save.isPending} onClick={() => save.mutate(s)}>Save</button>
        </div>
      </div>
      {save.error && <p className="text-sm text-red-600">{String(save.error)}</p>}
      <input className={input + " text-lg font-semibold"} value={s.title} onChange={(e) => edit({ title: e.target.value })} />
      <div className="grid gap-3 sm:grid-cols-5 text-sm">
        <label>Status<select className={input} value={s.status} onChange={(e) => edit({ status: e.target.value })}>{["quoting", "purchased", "delivered", "paid"].map((x) => <option key={x} value={x}>{x}</option>)}</select></label>
        <label>Customer<input className={input} value={s.customer} onChange={(e) => edit({ customer: e.target.value })} /></label>
        <label>Date<input type="date" className={input} value={s.date ?? ""} onChange={(e) => edit({ date: e.target.value })} /></label>
        <label>VAT %<input type="number" step="0.001" className={input} value={s.vat_rate} onChange={(e) => edit({ vat_rate: e.target.value })} /></label>
        <label>Withholding %<input type="number" step="0.001" className={input} value={s.withholding_rate} onChange={(e) => edit({ withholding_rate: e.target.value })} /></label>
      </div>

      <datalist id="store-names">{stores.data?.map((x) => <option key={x.id} value={x.name} />)}</datalist>
      <div className="overflow-x-auto bg-white border rounded-lg">
        <table className="text-sm min-w-[1400px]">
          <thead className="bg-slate-100 text-left"><tr>
            <th className="p-1.5">S/N</th><th>ITEM</th><th>QTY</th><th>UNIT</th>
            {s.store_labels.map((l, k) => <th key={k}><input list="store-names" className={cell + " font-medium"} value={l} onChange={(e) => edit({ store_labels: s.store_labels.map((x, j) => (j === k ? e.target.value : x)) })} /></th>)}
            <th>AVG UNIT PRICE</th><th>COMPANY BOUGHT FROM</th><th>PHONE</th><th>BUYING UNIT</th><th>BULK BUYING</th><th>BUYING UNIT (DIRECTOR)</th><th>BULK (DIRECTOR)</th><th>SELLING UNIT</th><th>BULK SALE</th><th></th></tr></thead>
          <tbody>{s.items.map((it, i) => (
            <tr key={i} className="border-t align-top">
              <td className="p-1.5">{i + 1}</td>
              <td className="min-w-72">
                <select className={cell + " mb-1"} value={it.product ?? ""} onChange={(e) => { const p = products.data?.find((x) => x.id === Number(e.target.value));
                  setItem(i, p ? { product: p.id, item: `${p.unit ? p.unit + ": " : ""}${p.description || p.name}`, unit: p.unit || it.unit } : { product: null }); }}>
                  <option value="">Choose a product…</option>{products.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
                <textarea rows={2} className={cell} value={it.item} onChange={(e) => setItem(i, { item: e.target.value })} /></td>
              <td className="w-16"><input type="number" step="0.001" className={cell} value={it.quantity} onChange={(e) => setItem(i, { quantity: e.target.value })} /></td>
              <td className="w-24"><input className={cell} value={it.unit} onChange={(e) => setItem(i, { unit: e.target.value })} /></td>
              {Array.from({ length: n }, (_, k) => <td key={k} className="w-24"><input type="number" step="0.01" className={cell} value={it.store_prices[k] ?? ""} onChange={(e) => setStore(i, k, e.target.value)} /></td>)}
              <td className="px-2 whitespace-nowrap">{avg(it) === null ? "-" : ghs(avg(it)!)}</td>
              <td className="w-40"><select className={cell} value={it.supplier_ref ?? ""} onChange={(e) => { const p = suppliers.data?.find((x) => x.id === Number(e.target.value));
                setItem(i, p ? { supplier_ref: p.id, supplier: p.name, phone: p.phone } : { supplier_ref: null, supplier: "", phone: "" }); }}>
                <option value="">Choose supplier…</option>{suppliers.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></td>
              <td className="w-32 px-2">{it.phone}</td>
              <td className="w-28"><input type="number" step="0.01" className={cell} value={it.buying_price ?? ""} onChange={(e) => setItem(i, { buying_price: e.target.value || null })} /></td>
              <td className="w-28"><input type="number" step="0.01" className={cell} title="Calculated as qty × unit price. Type a value to override (e.g. net of transport); clear to go back."
                placeholder={mul(it.quantity, it.buying_price)?.toFixed(2) ?? ""} value={it.bulk_buying_override ?? ""} onChange={(e) => setItem(i, { bulk_buying_override: e.target.value || null })} /></td>
              <td className="w-28"><input type="number" step="0.01" className={cell} value={it.director_price ?? ""} onChange={(e) => setItem(i, { director_price: e.target.value || null })} /></td>
              <td className="px-2 whitespace-nowrap">{mul(it.quantity, it.director_price) === null ? "" : ghs(mul(it.quantity, it.director_price)!)}</td>
              <td className="w-28"><input type="number" step="0.01" className={cell} value={it.selling_price ?? ""} onChange={(e) => setItem(i, { selling_price: e.target.value || null })} /></td>
              <td className="px-2 whitespace-nowrap">{mul(it.quantity, it.selling_price) === null ? "" : ghs(mul(it.quantity, it.selling_price)!)}</td>
              <td><button className="text-red-600 px-2" title="Remove row" onClick={() => edit({ items: s.items.filter((_, k) => k !== i) })}>✕</button></td>
            </tr>))}
            <tr className="border-t"><td /><td className="p-1.5 font-medium">TRANSPORT &amp; ANCILLIARY</td><td colSpan={n + 8} />
              <td className="w-28"><input type="number" step="0.01" className={cell} value={s.transport} onChange={(e) => edit({ transport: e.target.value })} /></td><td colSpan={5} /></tr>
          </tbody>
        </table>
      </div>
      <div className="flex gap-2">
        <button className="border rounded px-3 py-1.5 text-sm" onClick={() => edit({ items: [...s.items, blank(n)] })}>+ Add item</button>
        <button className="border rounded px-3 py-1.5 text-sm" onClick={() => edit({ store_labels: [...s.store_labels, `STORE ${n + 1}`], items: s.items.map((i) => ({ ...i, store_prices: [...i.store_prices, null] })) })}>+ Add store column</button>
      </div>

      <div className="grid gap-6 sm:grid-cols-2 bg-white border rounded-lg p-4 text-sm">
        <div className="space-y-1">{row("TOTAL buying (incl. transport)", buy)}{row("TOTAL (to Director)", dir)}{row("TOTAL sale", sale)}
          {row("PROFIT (Director total − buying)", dir - buy, true)}{row("SHARED TO DEPARTMENTS (remaining − Director total)", remaining - dir, true)}</div>
        <div className="space-y-1">{row(`VAT (${s.vat_rate}%)`, vat)}{row("NET TOTAL (sale + VAT)", sale + vat, true)}{row(`WITHHOLDINGS (${s.withholding_rate}%)`, wht)}{row("REMAINING (sale − withholding)", remaining)}</div>
      </div>
      <label className="block text-sm">Notes<textarea rows={2} className={input} value={s.notes} onChange={(e) => edit({ notes: e.target.value })} /></label>
      <button className="text-sm text-red-600" onClick={() => window.confirm("Delete this price sheet?") && del.mutate()}>Delete this sheet</button>
    </div>
  );
}
