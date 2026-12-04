import { useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs, upload } from "../lib/api";
import { Empty, Panel, btn } from "../components/ui";

type Sheet = { id: number; title: string; customer: string; date: string | null; updated_at: string; items: unknown[]; status: string; totals: { total_sale: string; profit: string } };

export default function PriceSheets() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const file = useRef<HTMLInputElement>(null);
  const list = useQuery({ queryKey: ["sheets"], queryFn: () => api<{ results: Sheet[] }>("/price-sheets/") });
  const create = useMutation({ mutationFn: () => api<Sheet>("/price-sheets/", { method: "POST", body: JSON.stringify({ items: [{ item: "", quantity: 1 }] }) }),
    onSuccess: (s) => nav(`/sheets/${s.id}`) });
  const imp = useMutation({ mutationFn: (f: File) => upload<Sheet>("/price-sheets/import/", f), onSuccess: (s) => { qc.invalidateQueries({ queryKey: ["sheets"] }); nav(`/sheets/${s.id}`); } });
  const dup = useMutation({ mutationFn: (id: number) => api(`/price-sheets/${id}/duplicate/`, { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["sheets"] }) });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <h1 className="text-2xl font-semibold text-navy-900">Price Sheets</h1>
        <div className="flex gap-2">
          <input ref={file} type="file" accept=".xlsx" hidden onChange={(e) => e.target.files?.[0] && imp.mutate(e.target.files[0])} />
          <button className="border rounded px-4 py-2 text-sm" onClick={() => file.current?.click()}>Import Excel</button>
          <button className={btn} onClick={() => create.mutate()}>New price sheet</button>
        </div>
      </div>
      {(imp.error || create.error) && <p className="text-sm text-red-600">{String(imp.error || create.error)}</p>}
      <Panel title="Saved sheets">
        {!list.data?.results.length ? <Empty>No sheets yet. Create one, or import your existing Excel file.</Empty> : (
          <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Title</th><th>Customer</th><th>Status</th><th>Items</th><th className="text-right">Total sale</th>
            <th className="text-right">Profit</th><th>Updated</th><th></th></tr></thead>
            <tbody>{list.data.results.map((s) => (<tr key={s.id} className="border-t"><td className="py-2"><Link className="text-accent" to={`/sheets/${s.id}`}>{s.title}</Link></td>
              <td>{s.customer}</td><td className="capitalize">{s.status}</td><td>{s.items.length}</td><td className="text-right">{ghs(s.totals.total_sale)}</td><td className="text-right">{ghs(s.totals.profit)}</td>
              <td>{s.updated_at.slice(0, 10)}</td><td><button className="text-accent" onClick={() => dup.mutate(s.id)}>Duplicate</button></td></tr>))}</tbody></table>)}
      </Panel>
    </div>
  );
}
