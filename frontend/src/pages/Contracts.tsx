import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Contract = { id: number; reference: string; title: string; customer_name: string; status: string; contract_value: string; contract_date: string };

export default function Contracts() {
  const qc = useQueryClient();
  const contracts = useQuery({ queryKey: ["contracts"], queryFn: () => api<{ results: Contract[] }>("/contracts/") });
  const customers = useQuery({ queryKey: ["customers"], queryFn: () => api<{ results: { id: number; name: string }[] }>("/customers/") });
  const [form, setForm] = useState({ customer: "", title: "", contract_date: new Date().toISOString().slice(0, 10),
    expected_completion_date: "", customer_reference: "", contract_value: "0" });
  const create = useMutation({
    mutationFn: () => api("/contracts/", { method: "POST", body: JSON.stringify({
      ...form, expected_completion_date: form.expected_completion_date || null }) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["contracts"] }); setForm({ ...form, title: "", customer_reference: "" }); },
  });
  const set = (k: string) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Contracts</h1>
      <Panel title="New contract">
        {!customers.data?.results.length ? <Empty>Add a customer first.</Empty> : (
          <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <Field label="Customer">
              <select className={input} value={form.customer} onChange={set("customer")} required>
                <option value="">Select…</option>
                {customers.data.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </Field>
            <Field label="Title"><input className={input} value={form.title} onChange={set("title")} required /></Field>
            <Field label="Customer's reference / PO no."><input className={input} value={form.customer_reference} onChange={set("customer_reference")} /></Field>
            <Field label="Contract date"><input type="date" className={input} value={form.contract_date} onChange={set("contract_date")} required /></Field>
            <Field label="Expected completion"><input type="date" className={input} value={form.expected_completion_date} onChange={set("expected_completion_date")} /></Field>
            <Field label="Contract value (GH₵)"><input type="number" step="0.01" min="0" className={input} value={form.contract_value} onChange={set("contract_value")} /></Field>
            <div><button className={btn} disabled={create.isPending}>Create contract</button></div>
          </form>
        )}
        {create.error && <p className="text-sm text-red-600 mt-2">{String(create.error)}</p>}
      </Panel>
      <Panel title="All contracts">
        {!contracts.data?.results.length ? <Empty>No contracts yet.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500"><tr><th>Ref</th><th>Title</th><th>Customer</th><th>Status</th><th className="text-right">Value</th></tr></thead>
            <tbody>{contracts.data.results.map((c) => (
              <tr key={c.id} className="border-t">
                <td className="py-1.5"><Link className="text-navy-700 underline" to={`/contracts/${c.id}`}>{c.reference}</Link></td>
                <td>{c.title}</td><td>{c.customer_name}</td><td className="capitalize">{c.status}</td>
                <td className="text-right">{ghs(c.contract_value)}</td></tr>
            ))}</tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
