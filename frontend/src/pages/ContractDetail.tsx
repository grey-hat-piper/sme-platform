import { FormEvent, useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import ContractProfit from "./ContractProfit";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Item = { id: number; line_no: number; description: string; specifications: string; quantity_required: string; unit: string;
  estimated_unit_cost: string; unit_selling_price: string; total_selling: string };
type Summary = {
  reference: string; status: string; customer: string; contract_value: string; items_selling_total: string; value_matches_items: boolean;
  estimated_procurement_cost: string; estimated_gross_profit: string; estimated_gross_margin_pct: string | null; basis: string;
  funding: { lines: { source: string; label: string; allocated: string; still_to_repay: string }[]; total_funded: string; total_still_to_repay: string; derivation: string };
};

export default function ContractDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["summary", id] }); qc.invalidateQueries({ queryKey: ["items", id] }); };
  const summary = useQuery({ queryKey: ["summary", id], queryFn: () => api<Summary>(`/contracts/${id}/summary/`) });
  const items = useQuery({ queryKey: ["items", id], queryFn: () => api<Item[]>(`/contracts/${id}/items/`) });
  const blank = { description: "", specifications: "", quantity_required: "1", unit: "pcs", estimated_unit_cost: "0", unit_selling_price: "0" };
  const [form, setForm] = useState(blank);
  const addItem = useMutation({
    mutationFn: () => api(`/contracts/${id}/items/`, { method: "POST", body: JSON.stringify(form) }),
    onSuccess: () => { setForm(blank); refresh(); },
  });
  const setStatus = useMutation({
    mutationFn: (status: string) => {
      const reason = status === "cancelled" ? window.prompt("Reason for cancelling?") ?? "" : "";
      return api(`/contracts/${id}/status/`, { method: "POST", body: JSON.stringify({ status, reason }) });
    },
    onSuccess: refresh,
  });
  const set = (k: string) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  const submit = (e: FormEvent) => { e.preventDefault(); addItem.mutate(); };

  if (summary.isLoading) return <p>Loading…</p>;
  if (summary.error || !summary.data) return <p className="text-red-600">{String(summary.error)}</p>;
  const s = summary.data;
  const next: Record<string, string[]> = { draft: ["active", "cancelled"], active: ["completed", "cancelled"], completed: [], cancelled: [] };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between gap-2">
        <h1 className="text-2xl font-semibold text-navy-900">{s.reference} <span className="text-base font-normal text-slate-500">· {s.customer}</span></h1>
        <div className="flex gap-2 items-center">
          <span className="text-sm capitalize px-2 py-1 rounded bg-slate-200">{s.status}</span>
          {next[s.status].map((n) => (
            <button key={n} className="text-sm border rounded px-3 py-1 capitalize" onClick={() => setStatus.mutate(n)}>Mark {n}</button>
          ))}
        </div>
      </div>
      {setStatus.error && <p className="text-sm text-red-600">{String(setStatus.error)}</p>}

      <Panel title="Estimate (not realised profit)">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-sm">
          <div><div className="text-slate-500">Contract value</div><div className="text-lg font-semibold">{ghs(s.contract_value)}</div></div>
          <div><div className="text-slate-500">Product lines selling total</div><div className="text-lg font-semibold">{ghs(s.items_selling_total)}</div>
            {!s.value_matches_items && <div className="text-amber-700 text-xs">Differs from contract value</div>}</div>
          <div><div className="text-slate-500">Estimated procurement cost</div><div className="text-lg font-semibold">{ghs(s.estimated_procurement_cost)}</div></div>
          <div><div className="text-slate-500">Estimated gross profit</div>
            <div className="text-lg font-semibold">{ghs(s.estimated_gross_profit)} {s.estimated_gross_margin_pct && <span className="text-sm text-slate-500">({s.estimated_gross_margin_pct}%)</span>}</div></div>
        </div>
        <p className="text-xs text-slate-500 mt-2">{s.basis}</p>
      </Panel>

      <ContractProfit id={id!} />

      <Panel title="Product lines">
        {!items.data?.length ? <Empty>No products yet. Add the first line below.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead className="text-left text-slate-500"><tr><th>#</th><th>Description</th><th className="text-right">Qty</th><th>Unit</th>
              <th className="text-right">Est. unit cost</th><th className="text-right">Unit price</th><th className="text-right">Total</th></tr></thead>
            <tbody>{items.data.map((i) => (
              <tr key={i.id} className="border-t align-top"><td className="py-1.5">{i.line_no}</td>
                <td>{i.description}<div className="text-xs text-slate-500">{i.specifications}</div></td>
                <td className="text-right">{i.quantity_required}</td><td>{i.unit}</td>
                <td className="text-right">{ghs(i.estimated_unit_cost)}</td><td className="text-right">{ghs(i.unit_selling_price)}</td>
                <td className="text-right">{ghs(i.total_selling)}</td></tr>
            ))}</tbody>
          </table></div>
        )}
        {(s.status === "draft" || s.status === "active") && (
          <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 mt-4 pt-4 border-t">
            <Field label="Description"><input className={input} value={form.description} onChange={set("description")} required /></Field>
            <Field label="Specifications"><input className={input} value={form.specifications} onChange={set("specifications")} /></Field>
            <Field label="Quantity"><input type="number" step="0.001" min="0.001" className={input} value={form.quantity_required} onChange={set("quantity_required")} required /></Field>
            <Field label="Unit"><input className={input} value={form.unit} onChange={set("unit")} /></Field>
            <Field label="Estimated unit cost"><input type="number" step="0.01" min="0" className={input} value={form.estimated_unit_cost} onChange={set("estimated_unit_cost")} /></Field>
            <Field label="Unit selling price"><input type="number" step="0.01" min="0" className={input} value={form.unit_selling_price} onChange={set("unit_selling_price")} /></Field>
            <div><button className={btn} disabled={addItem.isPending}>Add product line</button></div>
          </form>
        )}
        {addItem.error && <p className="text-sm text-red-600 mt-2">{String(addItem.error)}</p>}
      </Panel>

      <Panel title="Contract funding breakdown">
        <table className="w-full text-sm">
          <thead className="text-left text-slate-500"><tr><th>Source</th><th className="text-right">Put into contract</th><th className="text-right">Still to repay</th></tr></thead>
          <tbody>{s.funding.lines.map((l) => (
            <tr key={l.source} className="border-t"><td className="py-1.5">{l.label}</td>
              <td className="text-right">{ghs(l.allocated)}</td><td className="text-right">{ghs(l.still_to_repay)}</td></tr>
          ))}
            <tr className="border-t font-semibold"><td className="py-1.5">Total</td><td className="text-right">{ghs(s.funding.total_funded)}</td><td className="text-right">{ghs(s.funding.total_still_to_repay)}</td></tr>
          </tbody>
        </table>
        <p className="text-xs text-slate-500 mt-2">{s.funding.derivation} Supplier credit appears here once procurement is added.</p>
      </Panel>
    </div>
  );
}
