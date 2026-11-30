import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Req = { id: number; product_name: string; quantity: string; unit: string; quotation_count: number; preferred_quotation: number | null };
type Option = { quotation: number; supplier: string; supplier_location: string; supplier_phone: string; quoted_unit_price: string;
  transport_cost: string; additional_charges: string; total_cost: string; difference_from_lowest_total: string;
  is_lowest_total: boolean; is_expired: boolean; is_preferred: boolean; quotation_date: string };
type Cmp = { options: Option[]; stats: Record<string, string> | null; selection_reason: string; estimated_total_procurement_cost: string | null; note: string };

export default function PriceComparison() {
  const qc = useQueryClient();
  const [sel, setSel] = useState<number | null>(null);
  const reqs = useQuery({ queryKey: ["reqs"], queryFn: () => api<{ results: Req[] }>("/price-requirements/") });
  const suppliers = useQuery({ queryKey: ["suppliers"], queryFn: () => api<{ results: { id: number; name: string }[] }>("/suppliers/") });
  const cmp = useQuery({ queryKey: ["cmp", sel], enabled: sel !== null, queryFn: () => api<Cmp>(`/price-requirements/${sel}/comparison/`) });
  const [rf, setRf] = useState({ product_name: "", specifications: "", quantity: "1", unit: "pcs" });
  const today = new Date().toISOString().slice(0, 10);
  const [qf, setQf] = useState({ supplier: "", quoted_unit_price: "", transport_cost: "0", additional_charges: "0", quotation_date: today, valid_until: "" });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["cmp", sel] }); qc.invalidateQueries({ queryKey: ["reqs"] }); };

  const addReq = useMutation({
    mutationFn: () => api<Req>("/price-requirements/", { method: "POST", body: JSON.stringify(rf) }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["reqs"] }); setSel(r.id); setRf({ ...rf, product_name: "", specifications: "" }); },
  });
  const addQuote = useMutation({
    mutationFn: () => api(`/price-requirements/${sel}/quotations/`, { method: "POST",
      body: JSON.stringify({ ...qf, valid_until: qf.valid_until || null }) }),
    onSuccess: () => { setQf({ ...qf, quoted_unit_price: "" }); refresh(); },
  });
  const choose = useMutation({
    mutationFn: (quotation: number) => {
      const reason = window.prompt("Why are you choosing this supplier? (required)") ?? "";
      return api(`/price-requirements/${sel}/select-supplier/`, { method: "POST", body: JSON.stringify({ quotation, reason }) });
    },
    onSuccess: refresh,
  });
  const sr = (k: string) => (e: { target: { value: string } }) => setRf({ ...rf, [k]: e.target.value });
  const sq = (k: string) => (e: { target: { value: string } }) => setQf({ ...qf, [k]: e.target.value });
  const st = cmp.data?.stats;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Price comparison</h1>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-4">
          <Panel title="Items to price">
            <form onSubmit={(e: FormEvent) => { e.preventDefault(); addReq.mutate(); }} className="space-y-2">
              <Field label="Product"><input className={input} value={rf.product_name} onChange={sr("product_name")} required /></Field>
              <Field label="Specifications"><textarea className={input} rows={2} value={rf.specifications} onChange={sr("specifications")} /></Field>
              <div className="grid grid-cols-2 gap-2">
                <Field label="Quantity"><input type="number" step="0.001" min="0.001" className={input} value={rf.quantity} onChange={sr("quantity")} required /></Field>
                <Field label="Unit"><input className={input} value={rf.unit} onChange={sr("unit")} /></Field>
              </div>
              <button className={btn}>Add item</button>
            </form>
            <ul className="mt-3 divide-y text-sm">
              {reqs.data?.results.map((r) => (
                <li key={r.id}><button onClick={() => setSel(r.id)} className={`w-full text-left py-2 ${sel === r.id ? "font-semibold text-navy-900" : ""}`}>
                  {r.product_name} <span className="text-slate-500">× {r.quantity} · {r.quotation_count} quotes{r.preferred_quotation ? " · chosen" : ""}</span></button></li>
              ))}
            </ul>
          </Panel>
        </div>

        <div className="lg:col-span-2 space-y-4">
          {sel === null ? <Empty>Select or add an item to compare supplier prices.</Empty> : (
            <>
              <Panel title="Add a supplier quotation">
                <form onSubmit={(e: FormEvent) => { e.preventDefault(); addQuote.mutate(); }} className="grid gap-3 sm:grid-cols-3">
                  <Field label="Supplier">
                    <select className={input} value={qf.supplier} onChange={sq("supplier")} required>
                      <option value="">Select…</option>{suppliers.data?.results.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select></Field>
                  <Field label="Unit price (GH₵)"><input type="number" step="0.01" min="0" className={input} value={qf.quoted_unit_price} onChange={sq("quoted_unit_price")} required /></Field>
                  <Field label="Quotation date"><input type="date" className={input} value={qf.quotation_date} onChange={sq("quotation_date")} required /></Field>
                  <Field label="Transport"><input type="number" step="0.01" min="0" className={input} value={qf.transport_cost} onChange={sq("transport_cost")} /></Field>
                  <Field label="Other charges"><input type="number" step="0.01" min="0" className={input} value={qf.additional_charges} onChange={sq("additional_charges")} /></Field>
                  <Field label="Valid until"><input type="date" className={input} value={qf.valid_until} onChange={sq("valid_until")} /></Field>
                  <div><button className={btn} disabled={addQuote.isPending}>Add quotation</button></div>
                </form>
                {addQuote.error && <p className="text-sm text-red-600 mt-2">{String(addQuote.error)}</p>}
              </Panel>

              <Panel title="Comparison">
                {!cmp.data?.options.length ? <Empty>No quotations yet.</Empty> : (
                  <>
                    {st && (
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm mb-3">
                        <div><div className="text-slate-500">Lowest unit price</div><b>{ghs(st.lowest_unit_price)}</b></div>
                        <div><div className="text-slate-500">Highest</div><b>{ghs(st.highest_unit_price)}</b></div>
                        <div><div className="text-slate-500">Average</div><b>{ghs(st.average_unit_price)}</b></div>
                        <div><div className="text-slate-500">Spread</div><b>{ghs(st.unit_price_spread)}</b></div>
                      </div>
                    )}
                    <div className="overflow-x-auto"><table className="w-full text-sm">
                      <thead className="text-left text-slate-500"><tr><th>Supplier</th><th className="text-right">Unit</th><th className="text-right">Transport</th>
                        <th className="text-right">Other</th><th className="text-right">Total</th><th className="text-right">vs lowest</th><th /></tr></thead>
                      <tbody>{cmp.data.options.map((o) => (
                        <tr key={o.quotation} className={`border-t ${o.is_preferred ? "bg-green-50" : ""}`}>
                          <td className="py-1.5">{o.supplier}<div className="text-xs text-slate-500">{o.supplier_location} {o.supplier_phone} · {o.quotation_date}{o.is_expired ? " · EXPIRED" : ""}</div></td>
                          <td className="text-right">{ghs(o.quoted_unit_price)}</td><td className="text-right">{ghs(o.transport_cost)}</td>
                          <td className="text-right">{ghs(o.additional_charges)}</td>
                          <td className="text-right font-medium">{ghs(o.total_cost)}{o.is_lowest_total && <span className="ml-1 text-xs text-slate-500">(lowest)</span>}</td>
                          <td className="text-right">{Number(o.difference_from_lowest_total) ? `+${ghs(o.difference_from_lowest_total)}` : "—"}</td>
                          <td className="text-right">{o.is_preferred ? <span className="text-accent text-xs">Chosen</span> :
                            <button className="text-xs underline" onClick={() => choose.mutate(o.quotation)}>Choose</button>}</td></tr>
                      ))}</tbody>
                    </table></div>
                    {choose.error && <p className="text-sm text-red-600 mt-2">{String(choose.error)}</p>}
                    {cmp.data.estimated_total_procurement_cost && (
                      <p className="text-sm mt-3">Estimated procurement cost (chosen supplier): <b>{ghs(cmp.data.estimated_total_procurement_cost)}</b>
                        {cmp.data.selection_reason && <span className="text-slate-500"> — {cmp.data.selection_reason}</span>}</p>
                    )}
                    <p className="text-xs text-slate-500 mt-2">{cmp.data.note}</p>
                  </>
                )}
              </Panel>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
