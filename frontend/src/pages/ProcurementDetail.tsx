import { FormEvent, useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type PO = { id: number; reference: string; contract_reference: string; supplier_name: string; status: string;
  items: { id: number; description: string; quantity_ordered: string; agreed_unit_price: string; line_total: string; quantity_received: string }[];
  summary: { total_cost: string; amount_paid: string; outstanding_balance: string; payment_status: string; receipt_status: string } };
type Payment = { id: number; amount: string; date: string; kind: string; method: string; cash_book_reference: string; voided: boolean };
type Account = { id: number; name: string; current_balance: string };

export default function ProcurementDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const po = useQuery({ queryKey: ["po", id], queryFn: () => api<PO>(`/procurements/${id}/`) });
  const pays = useQuery({ queryKey: ["po-pay", id], queryFn: () => api<Payment[]>(`/procurements/${id}/payments/`) });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api<{ results: Account[] }>("/accounts/") });
  const today = new Date().toISOString().slice(0, 10);
  const [rec, setRec] = useState<Record<number, string>>({});
  const [recDate, setRecDate] = useState(today);
  const [pay, setPay] = useState({ amount: "", date: today, account: "", kind: "part", method: "bank_transfer", transaction_reference: "" });
  const refresh = () => ["po", "po-pay", "pos", "position"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));

  const receive = useMutation({
    mutationFn: () => api(`/procurements/${id}/receipts/`, { method: "POST", body: JSON.stringify({ date: recDate,
      items: Object.entries(rec).filter(([, q]) => Number(q) > 0).map(([pi, q]) => ({ procurement_item: Number(pi), quantity_received: q })) }) }),
    onSuccess: () => { setRec({}); refresh(); },
  });
  const pay_ = useMutation({
    mutationFn: () => api(`/procurements/${id}/payments/`, { method: "POST", body: JSON.stringify({ ...pay,
      idempotency_key: `pay-${id}-${crypto.randomUUID()}` }) }),
    onSuccess: () => { setPay({ ...pay, amount: "", transaction_reference: "" }); refresh(); },
  });
  const voidPay = useMutation({
    mutationFn: (pid: number) => api(`/supplier-payments/${pid}/void/`, { method: "POST", body: JSON.stringify({ reason: window.prompt("Reason for reversing this payment?") ?? "" }) }),
    onSuccess: refresh,
  });

  if (po.isLoading) return <p>Loading…</p>;
  if (po.error || !po.data) return <p className="text-red-600">{String(po.error)}</p>;
  const p = po.data, s = p.summary;
  const sp = (k: string) => (e: { target: { value: string } }) => setPay({ ...pay, [k]: e.target.value });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">{p.reference} <span className="text-base font-normal text-slate-500">· {p.supplier_name} · {p.contract_reference}</span></h1>
      <div className="grid gap-3 sm:grid-cols-4 text-sm">
        <div className="bg-white border rounded-lg p-3"><div className="text-slate-500">Total cost</div><b className="text-lg">{ghs(s.total_cost)}</b></div>
        <div className="bg-white border rounded-lg p-3"><div className="text-slate-500">Paid</div><b className="text-lg">{ghs(s.amount_paid)}</b></div>
        <div className="bg-white border rounded-lg p-3"><div className="text-slate-500">Still owed to supplier</div><b className="text-lg">{ghs(s.outstanding_balance)}</b></div>
        <div className="bg-white border rounded-lg p-3"><div className="text-slate-500">Status</div><b className="capitalize">{s.receipt_status.replace("_", " ")} · {s.payment_status.replace("_", " ")}</b></div>
      </div>

      <Panel title="Goods received">
        <table className="w-full text-sm">
          <thead className="text-left text-slate-500"><tr><th>Product</th><th className="text-right">Ordered</th><th className="text-right">Received</th><th className="text-right">Unit price</th><th className="text-right">Line total</th><th>Receive now</th></tr></thead>
          <tbody>{p.items.map((i) => (
            <tr key={i.id} className="border-t"><td className="py-1.5">{i.description}</td><td className="text-right">{i.quantity_ordered}</td>
              <td className="text-right">{i.quantity_received}</td><td className="text-right">{ghs(i.agreed_unit_price)}</td><td className="text-right">{ghs(i.line_total)}</td>
              <td><input type="number" step="0.001" min="0" className={input + " max-w-28"} value={rec[i.id] ?? ""} onChange={(e) => setRec({ ...rec, [i.id]: e.target.value })} /></td></tr>
          ))}</tbody>
        </table>
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); receive.mutate(); }} className="flex items-end gap-3 mt-3">
          <Field label="Date received"><input type="date" className={input} value={recDate} onChange={(e) => setRecDate(e.target.value)} /></Field>
          <button className={btn} disabled={receive.isPending}>Record goods received</button>
        </form>
        {receive.error && <p className="text-sm text-red-600 mt-2">{String(receive.error)}</p>}
      </Panel>

      <Panel title="Supplier payments">
        {!pays.data?.length ? <Empty>No payments yet.</Empty> : (
          <table className="w-full text-sm mb-3">
            <thead className="text-left text-slate-500"><tr><th>Date</th><th>Type</th><th>Cash book ref</th><th className="text-right">Amount</th><th /></tr></thead>
            <tbody>{pays.data.map((x) => (
              <tr key={x.id} className={`border-t ${x.voided ? "line-through text-slate-400" : ""}`}><td className="py-1.5">{x.date}</td><td className="capitalize">{x.kind}</td>
                <td>{x.cash_book_reference}</td><td className="text-right">{ghs(x.amount)}</td>
                <td className="text-right">{!x.voided && <button className="text-xs underline" onClick={() => voidPay.mutate(x.id)}>Reverse</button>}</td></tr>
            ))}</tbody>
          </table>
        )}
        {p.status !== "cancelled" && Number(s.outstanding_balance) > 0 && (
          <form onSubmit={(e: FormEvent) => { e.preventDefault(); pay_.mutate(); }} className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6 pt-3 border-t">
            <Field label="Amount"><input type="number" step="0.01" min="0.01" max={s.outstanding_balance} className={input} value={pay.amount} onChange={sp("amount")} required /></Field>
            <Field label="Date"><input type="date" className={input} value={pay.date} onChange={sp("date")} required /></Field>
            <Field label="Pay from">
              <select className={input} value={pay.account} onChange={sp("account")} required>
                <option value="">Select…</option>{accounts.data?.results.map((a) => <option key={a.id} value={a.id}>{a.name} ({ghs(a.current_balance)})</option>)}
              </select></Field>
            <Field label="Type"><select className={input} value={pay.kind} onChange={sp("kind")}><option value="deposit">Deposit</option><option value="part">Part payment</option><option value="final">Final payment</option></select></Field>
            <Field label="Method"><select className={input} value={pay.method} onChange={sp("method")}><option value="bank_transfer">Bank transfer</option><option value="cash">Cash</option><option value="mobile_money">Mobile money</option><option value="cheque">Cheque</option></select></Field>
            <Field label="Reference"><input className={input} value={pay.transaction_reference} onChange={sp("transaction_reference")} /></Field>
            <div><button className={btn} disabled={pay_.isPending}>Record payment</button></div>
          </form>
        )}
        {(pay_.error || voidPay.error) && <p className="text-sm text-red-600 mt-2">{String(pay_.error ?? voidPay.error)}</p>}
      </Panel>
    </div>
  );
}
