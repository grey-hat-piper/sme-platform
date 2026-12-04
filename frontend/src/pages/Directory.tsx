import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Panel, input } from "../components/ui";

type Sup = { name: string; phone: string; sheets: number; items: number; total_bought: string; last_used: string | null };
type Hist = { sheet: string; sheet_id: number; date: string; quantity: string; supplier: string; avg_market_price: string | null; buying_price: string | null; director_price: string | null; selling_price: string | null };
type It = { item: string; unit: string; times_used: number; last_buying_price: string | null; last_selling_price: string | null; last_supplier: string; history: Hist[] };
const money = (v: string | null) => (v === null ? "-" : ghs(v));

export function Suppliers() {
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["dir-suppliers"], queryFn: () => api<Sup[]>("/directory/suppliers/") });
  const rows = list.data?.filter((s) => (s.name + s.phone).toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-navy-900">Suppliers</h1>
      <p className="text-sm text-slate-600">Built automatically from the “Company bought from” and phone columns of your price sheets.</p>
      <input className={input + " max-w-sm"} placeholder="Search supplier or phone" value={q} onChange={(e) => setQ(e.target.value)} />
      <Panel title="Supplier directory">
        {!rows?.length ? <Empty>No suppliers yet. Fill in “Company bought from” on a price sheet.</Empty> : (
          <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Supplier</th><th>Phone</th><th>Sheets</th><th>Items</th><th className="text-right">Total bought</th><th>Last used</th></tr></thead>
            <tbody>{rows.map((s) => <tr key={s.name} className="border-t"><td className="py-1.5 font-medium">{s.name}</td><td>{s.phone}</td><td>{s.sheets}</td><td>{s.items}</td>
              <td className="text-right">{ghs(s.total_bought)}</td><td>{s.last_used}</td></tr>)}</tbody></table>)}
      </Panel>
    </div>
  );
}

export function Items() {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const list = useQuery({ queryKey: ["dir-items"], queryFn: () => api<It[]>("/directory/items/") });
  const rows = list.data?.filter((s) => s.item.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-navy-900">Items &amp; Prices</h1>
      <p className="text-sm text-slate-600">Every item you have priced, with its price history across sheets. Use it to see what you paid and sold for last time.</p>
      <input className={input + " max-w-sm"} placeholder="Search items" value={q} onChange={(e) => setQ(e.target.value)} />
      <Panel title="Item price history">
        {!rows?.length ? <Empty>No items yet.</Empty> : (
          <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Item</th><th>Used</th><th className="text-right">Last buying</th><th className="text-right">Last selling</th><th>Last supplier</th></tr></thead>
            <tbody>{rows.map((r) => (<>
              <tr key={r.item} className="border-t cursor-pointer hover:bg-slate-50" onClick={() => setOpen(open === r.item ? null : r.item)}>
                <td className="py-1.5 max-w-xl truncate" title={r.item}>{r.item}</td><td>{r.times_used}×</td><td className="text-right">{money(r.last_buying_price)}</td><td className="text-right">{money(r.last_selling_price)}</td><td>{r.last_supplier}</td></tr>
              {open === r.item && <tr key={r.item + "h"}><td colSpan={5} className="bg-slate-50 p-3">
                <table className="w-full text-xs"><thead className="text-left text-slate-500"><tr><th>Date</th><th>Sheet</th><th>Qty</th><th>Supplier</th><th className="text-right">Market avg</th><th className="text-right">Buying</th><th className="text-right">Director</th><th className="text-right">Selling</th></tr></thead>
                  <tbody>{r.history.map((h, i) => <tr key={i}><td>{h.date}</td><td><Link className="text-accent" to={`/sheets/${h.sheet_id}`}>{h.sheet}</Link></td><td>{h.quantity}</td><td>{h.supplier}</td>
                    <td className="text-right">{money(h.avg_market_price)}</td><td className="text-right">{money(h.buying_price)}</td><td className="text-right">{money(h.director_price)}</td><td className="text-right">{money(h.selling_price)}</td></tr>)}</tbody></table></td></tr>}
            </>))}</tbody></table>)}
      </Panel>
    </div>
  );
}
