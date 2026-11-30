import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Contract = { id: number; reference: string; title: string; status: string };
type Item = { id: number; line_no: number; description: string; quantity_required: string; estimated_unit_cost: string };
type PO = { id: number; reference: string; contract_reference: string; supplier_name: string; status: string; purchase_date: string;
  summary: { total_cost: string; amount_paid: string; outstanding_balance: string; payment_status: string; receipt_status: string; payment_overdue: boolean } };

export default function Procurement() {
  const qc = useQueryClient();
  const pos = useQuery({ queryKey: ["pos"], queryFn: () => api<{ results: PO[] }>("/procurements/") });
  const contracts = useQuery({ queryKey: ["contracts-active"], queryFn: () => api<{ results: Contract[] }>("/contracts/?status=active") });
  const suppliers = useQuery({ queryKey: ["suppliers"], queryFn: () => api<{ results: { id: number; name: string }[] }>("/suppliers/") });
  const [contract, setContract] = useState("");
  const items = useQuery({ queryKey: ["items", contract], enabled: !!contract, queryFn: () => api<Item[]>(`/contracts/${contract}/items/`) });
  const [f, setF] = useState({ supplier: "", purchase_date: new Date().toISOString().slice(0, 10), payment_due_date: "", additional_charges: "0" });
  const [lines, setLines] = useState<Record<number, { q: string; p: string }>>({});
  const [excess, setExcess] = useState("");

  const create = useMutation({
    mutationFn: () => api("/procurements/", { method: "POST", body: JSON.stringify({
      contract, ...f, payment_due_date: f.payment_due_date || null,
      items: Object.entries(lines).filter(([, v]) => Number(v.q) > 0).map(([id, v]) => ({ contract_item: Number(id), quantity_ordered: v.q, agreed_unit_price: v.p || "0" })),
      authorise_excess: !!excess, excess_reason: excess }) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["pos"] }); setLines({}); setExcess(""); },
  });
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Procurement</h1>
      <Panel title="New procurement (linked to an active contract)">
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Contract">
              <select className={input} value={contract} onChange={(e) => { setContract(e.target.value); setLines({}); }} required>
                <option value="">Select…</option>{contracts.data?.results.map((c) => <option key={c.id} value={c.id}>{c.reference} — {c.title}</option>)}
              </select></Field>
            <Field label="Supplier">
              <select className={input} value={f.supplier} onChange={set("supplier")} required>
                <option value="">Select…</option>{suppliers.data?.results.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select></Field>
            <Field label="Purchase date"><input type="date" className={input} value={f.purchase_date} onChange={set("purchase_date")} required /></Field>
            <Field label="Payment due (supplier credit)"><input type="date" className={input} value={f.payment_due_date} onChange={set("payment_due_date")} /></Field>
          </div>
          {items.data && (
            <table className="w-full text-sm">
              <thead className="text-left text-slate-500"><tr><th>Product</th><th>Required</th><th>Est. cost</th><th>Qty to order</th><th>Agreed unit price</th></tr></thead>
              <tbody>{items.data.map((i) => (
                <tr key={i.id} className="border-t"><td className="py-1">{i.line_no}. {i.description}</td><td>{i.quantity_required}</td><td>{ghs(i.estimated_unit_cost)}</td>
                  <td><input type="number" step="0.001" min="0" className={input + " max-w-28"} value={lines[i.id]?.q ?? ""}
                    onChange={(e) => setLines({ ...lines, [i.id]: { q: e.target.value, p: lines[i.id]?.p ?? i.estimated_unit_cost } })} /></td>
                  <td><input type="number" step="0.01" min="0" className={input + " max-w-32"} value={lines[i.id]?.p ?? ""}
                    onChange={(e) => setLines({ ...lines, [i.id]: { q: lines[i.id]?.q ?? "", p: e.target.value } })} /></td></tr>
              ))}</tbody>
            </table>
          )}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Additional charges (transport etc.)"><input type="number" step="0.01" min="0" className={input} value={f.additional_charges} onChange={set("additional_charges")} /></Field>
            <Field label="Authorise ordering above contract quantity? Reason"><input className={input} value={excess} onChange={(e) => setExcess(e.target.value)} placeholder="Leave blank normally" /></Field>
            <div className="flex items-end"><button className={btn} disabled={create.isPending}>Create procurement</button></div>
          </div>
          {create.error && <p className="text-sm text-red-600">{String(create.error)}</p>}
        </form>
      </Panel>
      <Panel title="Procurements">
        {!pos.data?.results.length ? <Empty>No procurements yet.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead className="text-left text-slate-500"><tr><th>Ref</th><th>Contract</th><th>Supplier</th><th>Receipt</th><th>Payment</th>
              <th className="text-right">Total</th><th className="text-right">Owed</th></tr></thead>
            <tbody>{pos.data.results.map((p) => (
              <tr key={p.id} className="border-t">
                <td className="py-1.5"><Link className="text-navy-700 underline" to={`/procurement/${p.id}`}>{p.reference}</Link></td>
                <td>{p.contract_reference}</td><td>{p.supplier_name}</td>
                <td className="capitalize">{p.summary.receipt_status.replace("_", " ")}</td>
                <td className="capitalize">{p.summary.payment_status.replace("_", " ")}{p.summary.payment_overdue && <span className="text-red-600"> · overdue</span>}</td>
                <td className="text-right">{ghs(p.summary.total_cost)}</td><td className="text-right">{ghs(p.summary.outstanding_balance)}</td></tr>
            ))}</tbody>
          </table></div>
        )}
      </Panel>
    </div>
  );
}
