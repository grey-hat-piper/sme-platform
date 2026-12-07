import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Panel } from "../components/ui";
import { BarChart, C, Donut, HBars, STATUS_COLOR } from "../components/charts";

type D = {
  kpis: { contracts: number; sale: string; cost: string; profit: string; margin_pct: string | null; avg_contract: string; paid: string; outstanding: string; expected: string; vat: string; withholding: string; active: number; overdue: number; awaiting_payment: { count: number; amount: string }; cost_ratio_pct: string | null };
  by_status: Record<string, { count: number; sale: string }>;
  monthly: { month: string; sale: string; cost: string; profit: string; count: number }[];
  top_customers: { name: string; sale: string; count: string }[];
  top_suppliers: { name: string; sale: string; items: string }[];
  top_products: { name: string; sale: string; qty: string }[];
  contracts: { id: number; reference: string; title: string; customer: string; status: string; sale: string; profit: string; margin: string | null }[];
  upcoming: { id: number; reference: string; title: string; delivery_date: string; days: number; sale: string }[];
};
const RANGES: [string, string][] = [["all", "All time"], ["year", "This year"], ["6m", "6 months"], ["3m", "3 months"]];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const label = (m: string) => `${MONTHS[Number(m.slice(5)) - 1]} ${m.slice(2, 4)}`;

export default function Dashboard() {
  const [range, setRange] = useState("all");
  const q = useQuery({ queryKey: ["dashboard", range], queryFn: () => api<D>(`/dashboard/?range=${range}`) });
  const d = q.data;
  const n = (v: string) => Number(v);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl sm:text-2xl font-semibold text-navy-900">Sales dashboard</h1>
        <div className="flex flex-wrap gap-1 bg-white border rounded-lg p-1">{RANGES.map(([k, l]) => (
          <button key={k} onClick={() => setRange(k)} className={`px-3 py-1.5 rounded text-sm ${range === k ? "bg-navy-700 text-white" : "text-slate-600"}`}>{l}</button>))}</div>
      </div>
      {q.isLoading && <p className="text-sm text-slate-500">Loading…</p>}
      {q.error && <p className="text-sm text-red-600">{String(q.error)}</p>}
      {d && (d.kpis.contracts === 0 ? <Panel title="No data"><Empty>No contracts in this period yet.</Empty></Panel> : <>
        <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">{[
          ["Total sales", ghs(d.kpis.sale), `${d.kpis.contracts} contracts · avg ${ghs(d.kpis.avg_contract)}`],
          ["Total cost", ghs(d.kpis.cost), "buying + transport"],
          ["Profit", ghs(d.kpis.profit), d.kpis.margin_pct ? `${d.kpis.margin_pct}% of sales` : ""],
          ["Still to collect", ghs(d.kpis.outstanding), `${ghs(d.kpis.paid)} already received`],
          ["Expected payments", ghs(d.kpis.expected), "sales + VAT − withholding"],
          ["Awaiting payment", ghs(d.kpis.awaiting_payment.amount), `${d.kpis.awaiting_payment.count} delivered, not yet paid`],
          ["Open contracts", String(d.kpis.active), d.kpis.overdue ? `${d.kpis.overdue} delivery overdue` : "none overdue"],
          ["VAT · Withholding", `${ghs(d.kpis.vat)} · ${ghs(d.kpis.withholding)}`, d.kpis.cost_ratio_pct ? `cost is ${d.kpis.cost_ratio_pct}% of sales` : ""],
        ].map(([l, v, s]) => <div key={l} className="bg-white border rounded-lg p-4"><p className="text-xs text-slate-500">{l}</p><p className="text-lg sm:text-xl font-semibold text-navy-900 mt-0.5 break-words">{v}</p><p className="text-xs text-slate-500 mt-0.5">{s}</p></div>)}</div>

        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2"><Panel title="Sales, cost and profit by month">
            <BarChart labels={d.monthly.map((m) => label(m.month))} series={[
              { name: "Sales", color: C.sale, values: d.monthly.map((m) => n(m.sale)) }, { name: "Cost", color: C.cost, values: d.monthly.map((m) => n(m.cost)) },
              { name: "Profit", color: C.profit, values: d.monthly.map((m) => n(m.profit)) }]} /></Panel></div>
          <Panel title="Sales by stage"><Donut centre={ghs(d.kpis.sale)} parts={Object.entries(d.by_status).map(([k, v]) => ({ name: k, value: n(v.sale), color: STATUS_COLOR[k], note: `${v.count}` }))} /></Panel>
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Panel title="Top customers"><HBars rows={d.top_customers.map((c) => ({ name: c.name, value: n(c.sale), note: `${c.count} contract${c.count === "1" ? "" : "s"}` }))} /></Panel>
          <Panel title="Top suppliers by spend"><HBars color={C.cost} rows={d.top_suppliers.map((p) => ({ name: p.name, value: n(p.sale), note: `${p.items} item${p.items === "1" ? "" : "s"}` }))} /></Panel>
          <Panel title="Top items by sales"><HBars color={C.profit} rows={d.top_products.map((p) => ({ name: p.name, value: n(p.sale), note: `${Number(p.qty)} sold` }))} /></Panel>
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2"><Panel title="Contracts ranked by sales">
            <div className="overflow-x-auto scroll-hint"><table className="w-full text-sm"><thead className="text-left text-slate-500"><tr><th>Contract</th><th>Customer</th><th>Status</th><th className="text-right">Sales</th><th className="text-right">Profit</th><th className="text-right">Margin</th></tr></thead>
              <tbody>{d.contracts.map((c) => (<tr key={c.id} className="border-t"><td className="py-1.5"><Link className="text-link" to={`/contracts/${c.id}`}>{c.reference}</Link> <span className="text-slate-500">{c.title}</span></td>
                <td>{c.customer || "—"}</td><td><span className="inline-block w-2 h-2 rounded-full mr-1.5" style={{ background: STATUS_COLOR[c.status] }} /><span className="capitalize">{c.status}</span></td>
                <td className="text-right">{ghs(c.sale)}</td><td className="text-right">{ghs(c.profit)}</td><td className="text-right">{c.margin ? `${c.margin}%` : "—"}</td></tr>))}</tbody></table></div></Panel></div>
          <Panel title="Deliveries coming up">{!d.upcoming.length ? <Empty>No pending deliveries with a deadline.</Empty> : (
            <ul className="space-y-3 text-sm">{d.upcoming.map((u) => (<li key={u.id}><Link className="text-link font-medium" to={`/contracts/${u.id}`}>{u.reference}</Link> <span className="text-slate-500">{u.title}</span>
              <div className={u.days < 0 ? "text-red-600" : "text-slate-600"}>{u.delivery_date} · {u.days < 0 ? `${-u.days} days overdue` : u.days === 0 ? "due today" : `in ${u.days} days`} · {ghs(u.sale)}</div></li>))}</ul>)}</Panel>
        </div>
        <p className="text-xs text-slate-500">Sales = quantity × selling price on each contract’s price sheet. Contracts are placed in time by their contract date (or the day they were created).</p>
      </>)}
    </div>
  );
}
