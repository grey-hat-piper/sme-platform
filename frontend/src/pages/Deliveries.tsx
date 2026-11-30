import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Empty, Field, Panel, btn, input } from "../components/ui";

type Contract = { id: number; reference: string; title: string };
type Row = { contract_item: number; line_no: number; description: string; unit: string; quantity_required: string; quantity_received: string;
  quantity_delivered: string; outstanding_to_deliver: string; received_not_delivered: string };
type Delivery = { id: number; reference: string; contract_reference: string; date: string; destination: string; recipient: string; status: string;
  items: { description: string; quantity_delivered: string }[] };

export default function Deliveries() {
  const qc = useQueryClient();
  const contracts = useQuery({ queryKey: ["contracts-active"], queryFn: () => api<{ results: Contract[] }>("/contracts/?status=active") });
  const [contract, setContract] = useState("");
  const progress = useQuery({ queryKey: ["progress", contract], enabled: !!contract, queryFn: () => api<{ items: Row[] }>(`/contracts/${contract}/progress/`) });
  const list = useQuery({ queryKey: ["deliveries"], queryFn: () => api<{ results: Delivery[] }>("/deliveries/") });
  const [qty, setQty] = useState<Record<number, string>>({});
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), destination: "", recipient: "", notes: "" });
  const [excess, setExcess] = useState("");
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  const create = useMutation({
    mutationFn: () => api("/deliveries/", { method: "POST", body: JSON.stringify({ contract, ...f, authorise_excess: !!excess, excess_reason: excess,
      items: Object.entries(qty).filter(([, q]) => Number(q) > 0).map(([ci, q]) => ({ contract_item: Number(ci), quantity_delivered: q })) }) }),
    onSuccess: () => { setQty({}); setExcess(""); qc.invalidateQueries({ queryKey: ["deliveries"] }); qc.invalidateQueries({ queryKey: ["progress", contract] }); },
  });
  const voidD = useMutation({
    mutationFn: (id: number) => api(`/deliveries/${id}/void/`, { method: "POST", body: JSON.stringify({ reason: window.prompt("Reason for voiding this delivery?") ?? "" }) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["deliveries"] }); qc.invalidateQueries({ queryKey: ["progress", contract] }); },
  });

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Deliveries</h1>
      <Panel title="Record a delivery">
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Contract">
              <select className={input} value={contract} onChange={(e) => { setContract(e.target.value); setQty({}); }} required>
                <option value="">Select…</option>{contracts.data?.results.map((c) => <option key={c.id} value={c.id}>{c.reference} — {c.title}</option>)}
              </select></Field>
            <Field label="Date"><input type="date" className={input} value={f.date} onChange={set("date")} required /></Field>
            <Field label="Destination"><input className={input} value={f.destination} onChange={set("destination")} /></Field>
            <Field label="Receiving officer"><input className={input} value={f.recipient} onChange={set("recipient")} /></Field>
          </div>
          {progress.data && (
            <table className="w-full text-sm">
              <thead className="text-left text-slate-500"><tr><th>Product</th><th className="text-right">Required</th><th className="text-right">Received</th>
                <th className="text-right">Delivered</th><th className="text-right">Outstanding</th><th>Deliver now</th></tr></thead>
              <tbody>{progress.data.items.map((r) => (
                <tr key={r.contract_item} className="border-t"><td className="py-1.5">{r.line_no}. {r.description}</td>
                  <td className="text-right">{r.quantity_required}</td><td className="text-right">{r.quantity_received}</td>
                  <td className="text-right">{r.quantity_delivered}</td><td className="text-right font-medium">{r.outstanding_to_deliver}</td>
                  <td><input type="number" step="0.001" min="0" className={input + " max-w-28"} value={qty[r.contract_item] ?? ""}
                    onChange={(e) => setQty({ ...qty, [r.contract_item]: e.target.value })} /></td></tr>
              ))}</tbody>
            </table>
          )}
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Notes"><input className={input} value={f.notes} onChange={set("notes")} /></Field>
            <Field label="Authorise over-delivery? Reason"><input className={input} value={excess} onChange={(e) => setExcess(e.target.value)} placeholder="Leave blank normally" /></Field>
            <div className="flex items-end"><button className={btn} disabled={create.isPending}>Record delivery</button></div>
          </div>
          {create.error && <p className="text-sm text-red-600">{String(create.error)}</p>}
        </form>
      </Panel>
      <Panel title="Delivery history">
        {!list.data?.results.length ? <Empty>No deliveries yet.</Empty> : (
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500"><tr><th>Ref</th><th>Contract</th><th>Date</th><th>Items</th><th>Recipient</th><th /></tr></thead>
            <tbody>{list.data.results.map((d) => (
              <tr key={d.id} className={`border-t align-top ${d.status === "voided" ? "line-through text-slate-400" : ""}`}>
                <td className="py-1.5">{d.reference}</td><td>{d.contract_reference}</td><td>{d.date}</td>
                <td>{d.items.map((i) => `${i.description} × ${i.quantity_delivered}`).join("; ")}</td><td>{d.recipient}</td>
                <td className="text-right">{d.status === "delivered" && <>
                  <button className="text-xs underline mr-3" onClick={() => api<unknown>(`/deliveries/${d.id}/note/`).then((n) => alert(JSON.stringify(n, null, 2)))}>Note</button>
                  <button className="text-xs underline" onClick={() => voidD.mutate(d.id)}>Void</button></>}</td></tr>
            ))}</tbody>
          </table>
        )}
      </Panel>
    </div>
  );
}
