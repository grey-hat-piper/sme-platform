import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Exp = { id: number; reference: string; date: string; category: string; description: string; amount: string; contract_reference: string | null; voided: boolean };
const CATS = ["transport", "fuel", "delivery", "labour", "communication", "admin", "bank_charges", "financing", "contract_misc", "other"];

export default function Expenses() {
  const qc = useQueryClient();
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api<{ results: { id: number; name: string }[] }>("/accounts/") });
  const contracts = useQuery({ queryKey: ["contracts-inv"], queryFn: () => api<{ results: { id: number; reference: string; title: string }[] }>("/contracts/") });
  const list = useQuery({ queryKey: ["expenses"], queryFn: () => api<{ results: Exp[] }>("/expenses/") });
  const blank = { date: new Date().toISOString().slice(0, 10), category: "transport", description: "", amount: "", account: "", contract: "", tax_treatment: "none" };
  const [f, setF] = useState(blank);
  const [confirm, setConfirm] = useState(false);
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["expenses"] }); qc.invalidateQueries({ queryKey: ["transactions"] }); };
  const create = useMutation({
    mutationFn: () => api("/expenses/", { method: "POST", body: JSON.stringify({ ...f, contract: f.contract || null, confirm_duplicate: confirm }) }),
    onSuccess: () => { setF({ ...blank, date: f.date }); setConfirm(false); refresh(); },
  });
  const voidE = useMutation({
    mutationFn: (id: number) => api(`/expenses/${id}/void/`, { method: "POST", body: JSON.stringify({ reason: window.prompt("Reason for reversing this expense?") ?? "" }) }),
    onSuccess: refresh,
  });
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Expenses</h1>
      <p className="text-sm text-slate-600">Operating costs only. Goods bought from suppliers are recorded under Procurement, so they are never counted twice.</p>
      <Panel title="Record an expense">
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Date"><input type="date" className={input} value={f.date} onChange={set("date")} required /></Field>
            <Field label="Category"><select className={input} value={f.category} onChange={set("category")}>{CATS.map((c) => <option key={c} value={c}>{c.replace("_", " ")}</option>)}</select></Field>
            <Field label="Description"><input className={input} value={f.description} onChange={set("description")} required /></Field>
            <Field label="Amount (GHS)"><input type="number" step="0.01" min="0" className={input} value={f.amount} onChange={set("amount")} required /></Field>
            <Field label="Paid from"><select className={input} value={f.account} onChange={set("account")} required><option value="">Select…</option>
              {accounts.data?.results.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
            <Field label="Contract (optional)"><select className={input} value={f.contract} onChange={set("contract")}><option value="">General business expense</option>
              {contracts.data?.results.map((c) => <option key={c.id} value={c.id}>{c.reference}</option>)}</select></Field>
            <Field label="Includes VAT?"><select className={input} value={f.tax_treatment} onChange={set("tax_treatment")}><option value="none">No / unknown</option><option value="vat_inclusive">Yes, VAT-inclusive</option></select></Field>
          </div>
          {create.error && <><p className="text-sm text-red-600">{String(create.error)}</p>
            {String(create.error).includes("supplier payment") && <label className="text-sm"><input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} /> This is a different cost; record it anyway</label>}</>}
          <button className={btn} disabled={create.isPending}>Record expense</button>
        </form>
      </Panel>
      <Panel title="Expenses">
        {!list.data?.results.length ? <Empty>No expenses yet.</Empty> : (
          <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Ref</th><th>Date</th><th>Category</th><th>Description</th><th>Contract</th><th className="text-right">Amount</th><th></th></tr></thead>
            <tbody>{list.data.results.map((e) => (<tr key={e.id} className={`border-t ${e.voided ? "opacity-50 line-through" : ""}`}><td className="py-1.5">{e.reference}</td><td>{e.date}</td>
              <td>{e.category.replace("_", " ")}</td><td>{e.description}</td><td>{e.contract_reference ?? "—"}</td><td className="text-right">{ghs(e.amount)}</td>
              <td>{!e.voided && <button className="text-red-600" onClick={() => voidE.mutate(e.id)}>Reverse</button>}</td></tr>))}</tbody></table>)}
        {voidE.error && <p className="text-sm text-red-600 mt-2">{String(voidE.error)}</p>}
      </Panel>
    </div>
  );
}
