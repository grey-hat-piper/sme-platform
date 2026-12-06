import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input, inputAuto } from "../components/ui";

type Pay = { id: number; account_name: string; date: string; amount: string; description: string };
type Data = { payments: Pay[]; expected: string; paid: string; balance: string };

/** Money received for a contract: each payment is income on a cash account (Accounts tab). */
export default function ContractPayments({ id }: { id: number }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["contract-payments", id], queryFn: () => api<Data>(`/supply-contracts/${id}/payments/`) });
  const accs = useQuery({ queryKey: ["cash-accounts"], queryFn: () => api<{ id: number; name: string }[]>("/cash-accounts/") });
  const [f, setF] = useState({ account: "", amount: "", date: new Date().toISOString().slice(0, 10), description: "" });
  const add = useMutation({
    mutationFn: () => api(`/supply-contracts/${id}/payments/`, { method: "POST", body: JSON.stringify({ ...f, account: Number(f.account) }) }),
    onSuccess: () => { setF({ ...f, amount: "", description: "" }); qc.invalidateQueries(); },
  });
  const d = q.data, bal = Number(d?.balance ?? 0);
  return (
    <Panel title="Payments received">
      {d && <div className="grid grid-cols-3 gap-2 text-center mb-4">
        {([["Expected", d.expected, ""], ["Received", d.paid, "text-emerald-700"], ["Balance", d.balance, bal > 0 ? "text-red-700" : "text-emerald-700"]] as const).map(([l, v, c]) =>
          <div key={l} className="border rounded-lg p-2 bg-slate-50"><div className="text-[10px] font-bold uppercase text-slate-500">{l}</div><div className={`font-semibold ${c}`}>{ghs(v)}</div></div>)}
        <p className="col-span-3 text-xs text-slate-500 text-left">Expected = sale + VAT − withholding. Fully paid contracts are marked “paid” automatically.</p></div>}
      {!d?.payments.length ? <Empty>No payments recorded yet.</Empty> : <div className="overflow-x-auto scroll-hint"><table className="text-sm">
        <thead><tr><th>Date</th><th>Into account</th><th>Note</th><th className="num">Amount</th></tr></thead>
        <tbody>{d.payments.map((p) => <tr key={p.id}><td>{p.date}</td><td>{p.account_name}</td><td>{p.description}</td><td className="num text-emerald-700">{ghs(p.amount)}</td></tr>)}</tbody></table></div>}
      <form className="flex flex-wrap items-end gap-2 mt-4 pt-4 border-t" onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate(); }}>
        <Field label="Amount (GHS)"><input required type="number" step="0.01" min="0.01" className={inputAuto + " w-36"} value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
        <Field label="Paid into"><select required className={inputAuto + " w-44"} value={f.account} onChange={(e) => setF({ ...f, account: e.target.value })}><option value="">Choose account…</option>{accs.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
        <Field label="Date"><input required type="date" className={inputAuto + " w-40"} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
        <div className="flex-1 min-w-32"><Field label="Note"><input className={input} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field></div>
        <button className={btn}>Record payment</button></form>
      {!accs.data?.length && <p className="text-xs text-slate-500 mt-2">Add an account first on the Accounts tab.</p>}
      {add.error && <p className="text-sm text-red-600 mt-2">{String(add.error)}</p>}
    </Panel>
  );
}
