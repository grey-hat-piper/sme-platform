import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Contract = { id: number; reference: string; title: string; customer_name?: string };
type CItem = { id: number; line_no: number; description: string; quantity_required: string; unit_selling_price: string };
type Invoice = { id: number; reference: string; contract_reference: string; customer_name: string; date: string; due_date: string | null; subtotal: string;
  vat_rate: string; vat_amount: string; original_vat: string; vat_adjusted: boolean; withholding_expected: string; total: string; paid: string;
  outstanding: string; payment_status: string; status: string };

const badge: Record<string, string> = { paid: "bg-green-100 text-green-800", overdue: "bg-red-100 text-red-800", void: "bg-slate-200 text-slate-600",
  partially_paid: "bg-amber-100 text-amber-800", unpaid: "bg-blue-100 text-blue-800" };

export default function Invoices() {
  const qc = useQueryClient();
  const contracts = useQuery({ queryKey: ["contracts-inv"], queryFn: () => api<{ results: Contract[] }>("/contracts/") });
  const list = useQuery({ queryKey: ["invoices"], queryFn: () => api<{ results: Invoice[] }>("/invoices/") });
  const [contract, setContract] = useState("");
  const items = useQuery({ queryKey: ["items", contract], enabled: !!contract, queryFn: () => api<CItem[]>(`/contracts/${contract}/items/`) });
  const [qty, setQty] = useState<Record<number, string>>({});
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), due_date: "", payment_terms: "", customer_invoice_ref: "" });
  const [flags, setFlags] = useState({ apply_vat: true, apply_withholding: true });
  const [excess, setExcess] = useState("");
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const done = () => qc.invalidateQueries({ queryKey: ["invoices"] });

  const create = useMutation({
    mutationFn: () => api("/invoices/", { method: "POST", body: JSON.stringify({ contract, ...f, due_date: f.due_date || null, ...flags,
      authorise_excess: !!excess, excess_reason: excess,
      items: Object.entries(qty).filter(([, q]) => Number(q) > 0).map(([ci, q]) => ({ contract_item: Number(ci), quantity: q })) }) }),
    onSuccess: () => { setQty({}); setExcess(""); done(); },
  });
  const act = useMutation({
    mutationFn: ({ id, path, body }: { id: number; path: string; body: object }) => api(`/invoices/${id}/${path}/`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: done,
  });
  const ask = (m: string) => window.prompt(m) ?? "";

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Invoices</h1>
      <Panel title="Issue an invoice (partial invoicing supported)">
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Contract"><select className={input} value={contract} onChange={(e) => { setContract(e.target.value); setQty({}); }} required>
              <option value="">Select…</option>{contracts.data?.results.map((c) => <option key={c.id} value={c.id}>{c.reference} — {c.title}</option>)}</select></Field>
            <Field label="Invoice date"><input type="date" className={input} value={f.date} onChange={set("date")} required /></Field>
            <Field label="Due date"><input type="date" className={input} value={f.due_date} onChange={set("due_date")} /></Field>
            <Field label="Customer's invoice / PO no."><input className={input} value={f.customer_invoice_ref} onChange={set("customer_invoice_ref")} /></Field>
          </div>
          {items.data && (
            <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Product</th><th className="text-right">Contract qty</th>
              <th className="text-right">Price</th><th>Invoice qty</th></tr></thead>
              <tbody>{items.data.map((r) => (<tr key={r.id} className="border-t"><td className="py-1.5">{r.line_no}. {r.description}</td>
                <td className="text-right">{r.quantity_required}</td><td className="text-right">{ghs(r.unit_selling_price)}</td>
                <td><input type="number" step="0.001" min="0" className={input + " max-w-28"} value={qty[r.id] ?? ""} onChange={(e) => setQty({ ...qty, [r.id]: e.target.value })} /></td></tr>))}</tbody></table>
          )}
          <div className="flex flex-wrap gap-4 text-sm">
            <label><input type="checkbox" checked={flags.apply_vat} onChange={(e) => setFlags({ ...flags, apply_vat: e.target.checked })} /> Charge VAT</label>
            <label><input type="checkbox" checked={flags.apply_withholding} onChange={(e) => setFlags({ ...flags, apply_withholding: e.target.checked })} /> Customer withholds tax</label>
            <input className={input + " max-w-sm"} placeholder="Reason, only if exceeding contract quantity" value={excess} onChange={(e) => setExcess(e.target.value)} />
          </div>
          {create.error && <p className="text-sm text-red-600">{String(create.error)}</p>}
          <button className={btn} disabled={create.isPending}>Issue invoice</button>
        </form>
      </Panel>
      <Panel title="All invoices">
        {!list.data?.results.length ? <Empty>No invoices yet.</Empty> : (
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Ref</th><th>Contract</th><th>Customer</th><th>Date</th>
            <th className="text-right">Subtotal</th><th className="text-right">VAT</th><th className="text-right">Total</th><th className="text-right">Paid</th><th className="text-right">Owing</th><th>Status</th><th></th></tr></thead>
            <tbody>{list.data.results.map((i) => (<tr key={i.id} className="border-t"><td className="py-1.5">{i.reference}</td><td>{i.contract_reference}</td><td>{i.customer_name}</td><td>{i.date}</td>
              <td className="text-right">{ghs(i.subtotal)}</td>
              <td className="text-right" title={i.vat_adjusted ? `Original ${i.original_vat}` : ""}>{ghs(i.vat_amount)}{i.vat_adjusted && " *"}</td>
              <td className="text-right">{ghs(i.total)}</td><td className="text-right">{ghs(i.paid)}</td><td className="text-right font-medium">{ghs(i.outstanding)}</td>
              <td><span className={`px-2 py-0.5 rounded text-xs ${badge[i.payment_status]}`}>{i.payment_status.replace("_", " ")}</span></td>
              <td className="whitespace-nowrap space-x-2">{i.status !== "void" && <>
                <button className="text-accent" onClick={() => { const v = ask("New VAT amount (GHS)?"); const r = v && ask("Reason for the adjustment?"); if (v && r) act.mutate({ id: i.id, path: "adjust-tax", body: { new_vat: v, reason: r } }); }}>Adjust VAT</button>
                <button className="text-red-600" onClick={() => { const r = ask("Reason for voiding?"); if (r) act.mutate({ id: i.id, path: "void", body: { reason: r } }); }}>Void</button></>}</td></tr>))}</tbody></table></div>
        )}
        {act.error && <p className="text-sm text-red-600 mt-2">{String(act.error)}</p>}
        <p className="text-xs text-slate-500 mt-2">* VAT manually adjusted; the original calculation is kept on record.</p>
      </Panel>
    </div>
  );
}
