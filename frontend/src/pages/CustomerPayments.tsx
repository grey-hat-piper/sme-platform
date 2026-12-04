import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Customer = { id: number; name: string };
type Account = { id: number; name: string };
type Invoice = { id: number; reference: string; contract_reference: string; outstanding: string };
type Payment = { id: number; reference: string; customer_name: string; date: string; cash_amount: string; withholding_amount: string; unallocated: string;
  voided: boolean; method: string; allocations: { invoice_reference: string; amount: string }[] };

export default function CustomerPayments() {
  const qc = useQueryClient();
  const customers = useQuery({ queryKey: ["customers"], queryFn: () => api<{ results: Customer[] }>("/customers/") });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api<{ results: Account[] }>("/accounts/") });
  const list = useQuery({ queryKey: ["cust-payments"], queryFn: () => api<{ results: Payment[] }>("/customer-payments/") });
  const [customer, setCustomer] = useState("");
  const invoices = useQuery({ queryKey: ["open-inv", customer], enabled: !!customer,
    queryFn: () => api<{ results: Invoice[] }>(`/invoices/?customer=${customer}`).then((r) => r.results.filter((i) => Number(i.outstanding) > 0)) });
  const [alloc, setAlloc] = useState<Record<number, string>>({});
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), cash_amount: "", withholding_amount: "", account: "", method: "bank_transfer", transaction_reference: "", notes: "" });
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["cust-payments"] }); qc.invalidateQueries({ queryKey: ["invoices"] }); qc.invalidateQueries({ queryKey: ["open-inv"] }); };

  const create = useMutation({
    mutationFn: () => api("/customer-payments/", { method: "POST", body: JSON.stringify({ customer, ...f, cash_amount: f.cash_amount || 0, withholding_amount: f.withholding_amount || 0,
      account: f.account || null, allocations: Object.entries(alloc).filter(([, a]) => Number(a) > 0).map(([invoice, amount]) => ({ invoice: Number(invoice), amount })) }) }),
    onSuccess: () => { setAlloc({}); setF({ ...f, cash_amount: "", withholding_amount: "", transaction_reference: "", notes: "" }); refresh(); },
  });
  const voidP = useMutation({
    mutationFn: (id: number) => api(`/customer-payments/${id}/void/`, { method: "POST", body: JSON.stringify({ reason: window.prompt("Reason for reversing this payment?") ?? "" }) }),
    onSuccess: refresh,
  });
  const received = Number(f.cash_amount || 0) + Number(f.withholding_amount || 0);
  const allocated = Object.values(alloc).reduce((s, v) => s + Number(v || 0), 0);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Customer Payments</h1>
      <Panel title="Record a payment received">
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Customer"><select className={input} value={customer} onChange={(e) => { setCustomer(e.target.value); setAlloc({}); }} required>
              <option value="">Select…</option>{customers.data?.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
            <Field label="Date"><input type="date" className={input} value={f.date} onChange={set("date")} required /></Field>
            <Field label="Cash received (GHS)"><input type="number" step="0.01" min="0" className={input} value={f.cash_amount} onChange={set("cash_amount")} /></Field>
            <Field label="Withheld by customer (GHS)"><input type="number" step="0.01" min="0" className={input} value={f.withholding_amount} onChange={set("withholding_amount")} /></Field>
            <Field label="Received into"><select className={input} value={f.account} onChange={set("account")}><option value="">—</option>
              {accounts.data?.results.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
            <Field label="Method"><select className={input} value={f.method} onChange={set("method")}>
              {["bank_transfer", "cash", "cheque", "mobile_money", "gifmis"].map((m) => <option key={m}>{m}</option>)}</select></Field>
            <Field label="Reference / cheque no."><input className={input} value={f.transaction_reference} onChange={set("transaction_reference")} /></Field>
            <Field label="Notes"><input className={input} value={f.notes} onChange={set("notes")} /></Field>
          </div>
          {invoices.data && (invoices.data.length === 0 ? <Empty>No open invoices for this customer; any amount will be held as an advance.</Empty> : (
            <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Invoice</th><th>Contract</th><th className="text-right">Outstanding</th><th>Apply</th></tr></thead>
              <tbody>{invoices.data.map((i) => (<tr key={i.id} className="border-t"><td className="py-1.5">{i.reference}</td><td>{i.contract_reference}</td>
                <td className="text-right">{ghs(i.outstanding)}</td>
                <td><input type="number" step="0.01" min="0" className={input + " max-w-32"} value={alloc[i.id] ?? ""} onChange={(e) => setAlloc({ ...alloc, [i.id]: e.target.value })} /></td></tr>))}</tbody></table>))}
          <p className="text-sm text-slate-600">Received {ghs(received)} · applied {ghs(allocated)} · held as customer advance {ghs(Math.max(received - allocated, 0))}</p>
          {create.error && <p className="text-sm text-red-600">{String(create.error)}</p>}
          <button className={btn} disabled={create.isPending}>Record payment</button>
        </form>
      </Panel>
      <Panel title="Payments">
        {!list.data?.results.length ? <Empty>No payments yet.</Empty> : (
          <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Ref</th><th>Customer</th><th>Date</th><th className="text-right">Cash</th>
            <th className="text-right">Withheld</th><th className="text-right">Advance</th><th>Applied to</th><th></th></tr></thead>
            <tbody>{list.data.results.map((p) => (<tr key={p.id} className={`border-t ${p.voided ? "opacity-50 line-through" : ""}`}><td className="py-1.5">{p.reference}</td>
              <td>{p.customer_name}</td><td>{p.date}</td><td className="text-right">{ghs(p.cash_amount)}</td><td className="text-right">{ghs(p.withholding_amount)}</td>
              <td className="text-right">{ghs(p.unallocated)}</td><td>{p.allocations.map((a) => `${a.invoice_reference}: ${ghs(a.amount)}`).join(", ")}</td>
              <td>{!p.voided && <button className="text-red-600" onClick={() => voidP.mutate(p.id)}>Reverse</button>}</td></tr>))}</tbody></table>)}
        {voidP.error && <p className="text-sm text-red-600 mt-2">{String(voidP.error)}</p>}
      </Panel>
    </div>
  );
}
