import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, SearchBox, btn, input } from "../components/ui";

export type Totals = Record<string, string>;
export type SC = { id: number; reference: string; title: string; customer: number | null; customer_name: string; contract_date: string | null; delivery_date: string | null;
  delivery_location: string; status: string; purchased_date: string | null; delivered_date: string | null; paid_date: string | null; notes: string;
  summary: { items: number; sheet_id: number | null; totals: Totals | null } };

export const STAGES = ["quoting", "purchased", "delivered", "paid"];
export const STAGE_STYLE: Record<string, string> = { quoting: "bg-slate-200 text-slate-700", purchased: "bg-blue-100 text-blue-800", delivered: "bg-amber-100 text-amber-800", paid: "bg-green-100 text-green-800" };
export const today = () => new Date().toISOString().slice(0, 10);
// overdue only while nothing has been delivered: a delivered date (or delivered/paid status) clears it
export const overdue = (c: SC) => !!c.delivery_date && c.delivery_date < today() && !c.delivered_date && c.status !== "delivered" && c.status !== "paid";

export default function SupplyContracts() {
  const nav = useNavigate();
  const list = useQuery({ queryKey: ["supply-contracts"], queryFn: () => api<SC[]>("/supply-contracts/") });
  const customers = useQuery({ queryKey: ["master", "customers"], queryFn: () => api<{ id: number; name: string }[]>("/master/customers/") });
  const [q, setQ] = useState("");
  const [stage, setStage] = useState("");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ title: "", customer: "", contract_date: today(), delivery_date: "", delivery_location: "" });
  const create = useMutation({
    mutationFn: () => api<SC>("/supply-contracts/", { method: "POST", body: JSON.stringify({ ...f, customer: f.customer || null, delivery_date: f.delivery_date || null }) }),
    onSuccess: (c) => nav(`/contracts/${c.id}`),
  });
  const all = list.data ?? [];
  const rows = all.filter((c) => (!stage || c.status === stage) && `${c.reference} ${c.title} ${c.customer_name}`.toLowerCase().includes(q.toLowerCase()));
  const n = (k: string, c: SC) => Number(c.summary.totals?.[k] ?? 0);
  const sum = (xs: SC[], k: string) => xs.reduce((t, c) => t + n(k, c), 0);
  const open_ = all.filter((c) => c.status !== "paid");
  const cards = [
    ["Contracts", String(all.length), `${open_.length} not yet paid`],
    ["To deliver", String(all.filter((c) => !c.delivered_date && (c.status === "quoting" || c.status === "purchased")).length), `${all.filter(overdue).length} overdue`],
    ["Awaiting payment", ghs(sum(all.filter((c) => c.status === "delivered"), "expected_payment")), `${all.filter((c) => c.status === "delivered").length} delivered, unpaid`],
    ["Expected profit (open)", ghs(sum(open_, "profit")), "Director total − buying"],
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <h1 className="text-2xl font-semibold text-navy-900">Contracts</h1>
        <button className={btn} onClick={() => setOpen(!open)}>{open ? "Close" : "New contract"}</button>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {cards.map(([l, v, s]) => <div key={l} className="bg-white border rounded-lg p-4"><p className="text-xs text-slate-500">{l}</p><p className="text-lg sm:text-xl font-semibold text-navy-900 break-words">{v}</p><p className="text-xs text-slate-500">{s}</p></div>)}
      </div>
      {open && (
        <Panel title="New supplies contract">
          <form onSubmit={(e: FormEvent) => { e.preventDefault(); create.mutate(); }} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5 items-end">
            <Field label="Contract title"><input className={input} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} placeholder="e.g. Office provisions" required /></Field>
            <Field label="Customer"><select className={input} value={f.customer} onChange={(e) => setF({ ...f, customer: e.target.value })}><option value="">—</option>
              {customers.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
            <Field label="Contract date"><input type="date" className={input} value={f.contract_date} onChange={(e) => setF({ ...f, contract_date: e.target.value })} /></Field>
            <Field label="Delivery deadline"><input type="date" className={input} value={f.delivery_date} onChange={(e) => setF({ ...f, delivery_date: e.target.value })} /></Field>
            <Field label="Delivery location"><input className={input} value={f.delivery_location} onChange={(e) => setF({ ...f, delivery_location: e.target.value })} /></Field>
            <div className="lg:col-span-5 flex items-center gap-3"><button className={btn} disabled={create.isPending}>Create contract</button>
              <span className="text-xs text-slate-500">Customers are added under the Customers tab. The price sheet is created for you.</span>
              {create.error && <span className="text-sm text-red-600">{String(create.error)}</span>}</div>
          </form>
        </Panel>)}
      <div className="flex flex-wrap gap-2 items-center">
        <SearchBox value={q} onChange={setQ} placeholder="Search reference, title, customer" />
        {["", ...STAGES].map((s) => <button key={s} onClick={() => setStage(s)} className={`px-3 py-1.5 rounded text-sm border capitalize ${stage === s ? "bg-navy-700 text-white" : "bg-white"}`}>{s || "All"}</button>)}
      </div>
      <Panel title={`Contracts (${rows.length})`}>
        {!rows.length ? <Empty>No contracts yet. Click “New contract”.</Empty> : (
          <div className="overflow-x-auto scroll-hint"><table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Ref</th><th>Title</th><th>Customer</th><th>Delivery</th><th>Status</th>
            <th>Items</th><th className="text-right">Cost</th><th className="text-right">Total sale</th><th className="text-right">Expected payment</th><th className="text-right">Profit</th></tr></thead>
            <tbody>{rows.map((c) => (<tr key={c.id} className="border-t">
              <td className="py-2 whitespace-nowrap"><Link className="text-link font-medium" to={`/contracts/${c.id}`}>{c.reference}</Link></td>
              <td><Link to={`/contracts/${c.id}`}>{c.title}</Link></td><td>{c.customer_name || "—"}</td>
              <td className={overdue(c) ? "text-red-600 font-medium" : ""}>{c.delivery_date ?? "—"}{overdue(c) && " (overdue)"}</td>
              <td><span className={`px-2 py-0.5 rounded text-xs capitalize ${STAGE_STYLE[c.status]}`}>{c.status}</span></td><td>{c.summary.items}</td>
              <td className="text-right">{ghs(n("total_buying", c))}</td><td className="text-right">{ghs(n("total_sale", c))}</td><td className="text-right font-medium">{ghs(n("expected_payment", c))}</td><td className="text-right font-medium">{ghs(n("profit", c))}</td></tr>))}</tbody></table></div>)}
      </Panel>
    </div>
  );
}
