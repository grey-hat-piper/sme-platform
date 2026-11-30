import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Customer = { id: number; name: string; category: string; contact_person: string; phone: string; payment_terms: string };
const CATEGORIES: Record<string, string> = {
  government: "Government / ministry", mmda: "MMDA", private: "Private company",
};

export default function Customers() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ["customers"], queryFn: () => api<{ results: Customer[] }>("/customers/") });
  const [form, setForm] = useState({ name: "", category: "government", contact_person: "", phone: "", payment_terms: "" });
  const create = useMutation({
    mutationFn: () => api("/customers/", { method: "POST", body: JSON.stringify(form) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["customers"] }); setForm({ ...form, name: "", contact_person: "", phone: "" }); },
  });
  const set = (k: string) => (e: { target: { value: string } }) => setForm({ ...form, [k]: e.target.value });
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Customers</h1>
      <Panel title="New customer">
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="Name"><input className={input} value={form.name} onChange={set("name")} required /></Field>
          <Field label="Category">
            <select className={input} value={form.category} onChange={set("category")}>
              {Object.entries(CATEGORIES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <Field label="Contact person"><input className={input} value={form.contact_person} onChange={set("contact_person")} /></Field>
          <Field label="Phone"><input className={input} value={form.phone} onChange={set("phone")} /></Field>
          <Field label="Payment terms"><input className={input} value={form.payment_terms} onChange={set("payment_terms")} /></Field>
          <div className="flex items-end"><button className={btn} disabled={create.isPending}>Save customer</button></div>
        </form>
        {create.error && <p className="text-sm text-red-600 mt-2">{String(create.error)}</p>}
      </Panel>
      <Panel title="All customers">
        {!data?.results.length ? <Empty>No customers yet.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500"><tr><th>Name</th><th>Category</th><th>Contact</th><th>Terms</th></tr></thead>
            <tbody>{data.results.map((c) => (
              <tr key={c.id} className="border-t"><td className="py-1.5">{c.name}</td><td>{CATEGORIES[c.category]}</td>
                <td>{c.contact_person} {c.phone}</td><td>{c.payment_terms}</td></tr>
            ))}</tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
