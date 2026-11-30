import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Supplier = { id: number; name: string; contact_person: string; phone: string; location: string };
type Balance = { supplier_id: number; total_purchases: string; paid: string; outstanding: string; overdue: string };

export default function Suppliers() {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["suppliers"], queryFn: () => api<{ results: Supplier[] }>("/suppliers/") });
  const bal = useQuery({ queryKey: ["supplier-balances"], queryFn: () => api<Balance[]>("/supplier-balances/") });
  const [f, setF] = useState({ name: "", contact_person: "", phone: "", location: "" });
  const create = useMutation({
    mutationFn: () => api("/suppliers/", { method: "POST", body: JSON.stringify(f) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["suppliers"] }); setF({ name: "", contact_person: "", phone: "", location: "" }); },
  });
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const byId = new Map((bal.data ?? []).map((b) => [b.supplier_id, b]));
  const submit = (e: FormEvent) => { e.preventDefault(); create.mutate(); };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Suppliers</h1>
      <Panel title="New supplier / vendor">
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Name"><input className={input} value={f.name} onChange={set("name")} required /></Field>
          <Field label="Contact person"><input className={input} value={f.contact_person} onChange={set("contact_person")} /></Field>
          <Field label="Phone"><input className={input} value={f.phone} onChange={set("phone")} /></Field>
          <Field label="Location / shop"><input className={input} value={f.location} onChange={set("location")} /></Field>
          <div><button className={btn} disabled={create.isPending}>Save supplier</button></div>
        </form>
        {create.error && <p className="text-sm text-red-600 mt-2">{String(create.error)}</p>}
      </Panel>
      <Panel title="Suppliers and what we owe them">
        {!list.data?.results.length ? <Empty>No suppliers yet.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500"><tr><th>Name</th><th>Contact</th><th>Location</th>
              <th className="text-right">Purchases</th><th className="text-right">Paid</th><th className="text-right">Owed</th><th className="text-right">Overdue</th></tr></thead>
            <tbody>{list.data.results.map((s) => {
              const b = byId.get(s.id);
              return (
                <tr key={s.id} className="border-t"><td className="py-1.5">{s.name}</td><td>{s.contact_person} {s.phone}</td><td>{s.location}</td>
                  <td className="text-right">{b ? ghs(b.total_purchases) : "—"}</td><td className="text-right">{b ? ghs(b.paid) : "—"}</td>
                  <td className="text-right">{b ? ghs(b.outstanding) : "—"}</td>
                  <td className={`text-right ${b && Number(b.overdue) > 0 ? "text-red-600 font-medium" : ""}`}>{b ? ghs(b.overdue) : "—"}</td></tr>
              );
            })}</tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
