import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Panel, SearchBox } from "../components/ui";

type Hist = { sheet: string; sheet_id: number; contract_id: number | null; date: string; quantity: string; supplier: string; avg_market_price: string | null; buying_price: string | null; director_price: string | null; selling_price: string | null };
type It = { key: string; description: string; item: string; unit: string; times_used: number; last_buying_price: string | null; last_selling_price: string | null; last_supplier: string; history: Hist[] };
const money = (v: string | null) => (v === null ? "-" : ghs(v));

export function Items() {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const list = useQuery({ queryKey: ["dir-items"], queryFn: () => api<It[]>("/directory/items/") });
  const rows = list.data?.filter((s) => `${s.item} ${s.description} ${s.last_supplier}`.toLowerCase().includes(q.trim().toLowerCase()));
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-navy-900">Price History</h1>
      <p className="text-sm text-slate-600">Every item you have priced, with its price history across sheets. Use it to see what you paid and sold for last time.</p>
      <SearchBox value={q} onChange={setQ} placeholder="Search items, suppliers" />
      <Panel title="Item price history">
        {!rows?.length ? <Empty>No items yet.</Empty> : (
          <div className="overflow-x-auto scroll-hint"><table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Item</th><th>Used</th><th className="text-right">Last buying</th><th className="text-right">Last selling</th><th>Last supplier</th></tr></thead>
            <tbody>{rows.map((r) => (<>
              <tr key={r.key} className="border-t cursor-pointer hover:bg-slate-50" onClick={() => setOpen(open === r.key ? null : r.key)}>
                <td className="py-1.5" title={r.description || r.item}><div className="font-medium">{r.item}</div>{r.description && <div className="text-xs text-slate-500">{r.description}</div>}</td><td>{r.times_used}×</td><td className="text-right">{money(r.last_buying_price)}</td><td className="text-right">{money(r.last_selling_price)}</td><td>{r.last_supplier}</td></tr>
              {open === r.key && <tr key={r.key + "h"}><td colSpan={5} className="bg-slate-50 p-3">
                <div className="overflow-x-auto scroll-hint"><table className="w-full text-xs"><thead className="text-left text-slate-500"><tr><th>Date</th><th>Sheet</th><th>Qty</th><th>Supplier</th><th className="text-right">Market avg</th><th className="text-right">Buying</th><th className="text-right">Director</th><th className="text-right">Selling</th></tr></thead>
                  <tbody>{r.history.map((h, i) => <tr key={i}><td>{h.date}</td><td>{h.contract_id ? <Link className="text-link" to={`/contracts/${h.contract_id}`}>{h.sheet}</Link> : h.sheet}</td><td>{h.quantity}</td><td>{h.supplier}</td>
                    <td className="text-right">{money(h.avg_market_price)}</td><td className="text-right">{money(h.buying_price)}</td><td className="text-right">{money(h.director_price)}</td><td className="text-right">{money(h.selling_price)}</td></tr>)}</tbody></table></div></td></tr>}
            </>))}</tbody></table></div>)}
      </Panel>
    </div>
  );
}
