import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Rule = { id: number; kind: string; name: string; rate: string; base: string; prices_include_tax: boolean; is_active: boolean; source_note: string };
type Scheme = { scheme: { name: string; contractor_pct: string; departments: { name: string; pct: string }[] } | null };
type Tax = Record<string, string | string[] | { invoice: string; original: string; adjusted: string; reason: string }[]>;

export default function Settings() {
  const qc = useQueryClient();
  const rules = useQuery({ queryKey: ["rules"], queryFn: () => api<{ results: Rule[] }>("/tax-rules/") });
  const scheme = useQuery({ queryKey: ["scheme"], queryFn: () => api<Scheme>("/share-scheme/") });
  const tax = useQuery({ queryKey: ["tax-summary"], queryFn: () => api<Tax>("/tax-summary/") });
  const [nr, setNr] = useState({ kind: "vat_sales", name: "", rate: "", base: "subtotal" });
  const addRule = useMutation({
    mutationFn: async () => { const r = await api<Rule>("/tax-rules/", { method: "POST", body: JSON.stringify({ ...nr, effective_from: new Date().toISOString().slice(0, 10), source_note: "Entered by owner" }) });
      return api(`/tax-rules/${r.id}/activate/`, { method: "POST" }); },
    onSuccess: () => { setNr({ ...nr, name: "", rate: "" }); qc.invalidateQueries({ queryKey: ["rules"] }); qc.invalidateQueries({ queryKey: ["tax-summary"] }); },
  });
  const activate = useMutation({ mutationFn: (id: number) => api(`/tax-rules/${id}/activate/`, { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["rules"] }) });
  const [sh, setSh] = useState({ contractor_pct: "", departments: "" });
  const saveScheme = useMutation({
    mutationFn: () => api("/share-scheme/", { method: "POST", body: JSON.stringify({ contractor_pct: sh.contractor_pct,
      departments: sh.departments.split("\n").map((l) => l.split(":")).filter((p) => p[0]?.trim() && p[1]).map((p) => ({ name: p[0].trim(), pct: p[1].trim() })) }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scheme"] }),
  });
  const t = tax.data;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Settings</h1>
      <Panel title="Tax rules (applied to new invoices; issued invoices keep their original rates)">
        {!rules.data?.results.length ? <Empty>Loading…</Empty> : (
          <table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Kind</th><th>Name</th><th className="text-right">Rate %</th><th>Note</th><th></th></tr></thead>
            <tbody>{rules.data.results.map((r) => (<tr key={r.id} className="border-t"><td className="py-1.5">{r.kind.replace("_", " ")}</td><td>{r.name}</td><td className="text-right">{r.rate}</td>
              <td className="text-slate-500">{r.source_note}</td><td>{r.is_active ? <span className="text-green-700">Active</span> : <button className="text-accent" onClick={() => activate.mutate(r.id)}>Activate</button>}</td></tr>))}</tbody></table>)}
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); addRule.mutate(); }} className="grid gap-3 sm:grid-cols-5 mt-4 items-end">
          <Field label="Kind"><select className={input} value={nr.kind} onChange={(e) => setNr({ ...nr, kind: e.target.value })}>
            <option value="vat_sales">VAT on sales</option><option value="vat_purchase">VAT on purchases</option><option value="withholding">Withholding</option></select></Field>
          <Field label="Name"><input className={input} value={nr.name} onChange={(e) => setNr({ ...nr, name: e.target.value })} required /></Field>
          <Field label="Rate %"><input type="number" step="0.001" className={input} value={nr.rate} onChange={(e) => setNr({ ...nr, rate: e.target.value })} required /></Field>
          <Field label="Withholding base"><select className={input} value={nr.base} onChange={(e) => setNr({ ...nr, base: e.target.value })}><option value="subtotal">Subtotal</option><option value="total">Subtotal + VAT</option></select></Field>
          <button className={btn}>Add &amp; activate</button>
        </form>
        {(addRule.error || activate.error) && <p className="text-sm text-red-600 mt-2">{String(addRule.error || activate.error)}</p>}
      </Panel>
      <Panel title="Tax summary (estimate)">
        {t && (<div className="grid gap-2 sm:grid-cols-2 text-sm">
          {[["Output VAT on sales", "output_vat_on_sales"], ["Input VAT (expenses)", "input_vat_expenses"], ["Input VAT (procurement, estimate)", "input_vat_procurement_estimate"],
            ["Net VAT estimate", "net_vat_estimate"], ["VAT payments made", "vat_payments_made"], ["Withheld by customers", "withholding_deducted_by_customers"]].map(([l, k]) =>
            <div key={k} className="flex justify-between border-b py-1"><span>{l}</span><b>{ghs(t[k] as string)}</b></div>)}
          <ul className="sm:col-span-2 text-xs text-slate-500 list-disc pl-5">{(t.assumptions as string[]).map((a) => <li key={a}>{a}</li>)}</ul></div>)}
      </Panel>
      <Panel title="Profit share (proposal only; nothing is posted automatically)">
        {scheme.data?.scheme ? <p className="text-sm mb-3">Active: contractor {scheme.data.scheme.contractor_pct}% of net profit; remainder split {scheme.data.scheme.departments.map((d) => `${d.name} ${d.pct}%`).join(", ") || "—"}.</p> : <Empty>No scheme set.</Empty>}
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); saveScheme.mutate(); }} className="grid gap-3 sm:grid-cols-3 items-end">
          <Field label="Contractor % of net profit"><input type="number" step="0.001" className={input} value={sh.contractor_pct} onChange={(e) => setSh({ ...sh, contractor_pct: e.target.value })} required /></Field>
          <Field label="Departments (one per line, Name: %)"><textarea className={input} rows={3} value={sh.departments} onChange={(e) => setSh({ ...sh, departments: e.target.value })} /></Field>
          <button className={btn}>Save scheme</button>
        </form>
        {saveScheme.error && <p className="text-sm text-red-600 mt-2">{String(saveScheme.error)}</p>}
      </Panel>
    </div>
  );
}
