import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Field, Panel, SearchBox, btn, has, input, inputAuto } from "../components/ui";
import { BarChart, C, HBars } from "../components/charts";

type Acc = { id: number; name: string; kind: string; opening_balance: string; notes: string; is_active: boolean };
type Sum = {
  kpis: { cash: string; owed: string; net: string; received: string; accounts: number };
  accounts: { id: number; name: string; kind: string; balance: string; money_in: string; money_out: string }[];
  due_soon: { id: number; lender: string; due_date: string; outstanding: string; days: number }[];
  monthly: { month: string; money_in: string; money_out: string }[];
  spending: { name: string; value: string }[];
};
type Tx = { id: number; account: number; account_name: string; date: string; direction: "in" | "out"; amount: string; category: string; party: string; description: string; loan: number | null };
type Loan = { id: number; lender: string; kind: string; principal: string; interest_rate: string; date_taken: string; due_date: string | null; account: number | null; purpose: string;
  figures: { repaid: string; total_due: string; outstanding: string; status: string; interest: string; progress: number } };

const KINDS: Record<string, string> = { bank: "Bank", momo: "Mobile money", cash: "Cash", other: "Other" };
const LOAN_KINDS: Record<string, string> = { loan: "Loan", credit: "Supplier credit", advance: "Customer advance", capital: "Owner capital" };
const CATS = ["Contract payment", "Purchases", "Transport", "Fuel", "Salaries", "Rent", "Utilities", "Tax", "Bank charges", "Owner drawings", "Other"];
const STATUS: Record<string, string> = { open: "bg-amber-100 text-amber-800", overdue: "bg-red-100 text-red-700", settled: "bg-emerald-100 text-emerald-700", capital: "bg-slate-200 text-slate-700" };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const today = () => new Date().toISOString().slice(0, 10);
const Err = ({ e }: { e: unknown }) => (e ? <p className="text-sm text-red-600">{String(e)}</p> : null);
const Kpi = ({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: string }) => (
  <div className="bg-white border rounded-lg p-4 border-l-4 border-l-accent"><div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">{label}</div>
    <div className={`text-xl font-semibold mt-1 ${tone ?? "text-navy-900"}`}>{value}</div>{note && <div className="text-xs text-slate-500 mt-0.5">{note}</div>}</div>);

export default function Accounts() {
  const [tab, setTab] = useState<"overview" | "transactions" | "loans">("overview");
  return (
    <div className="space-y-5">
      <div><h1 className="text-2xl font-semibold text-navy-900">Accounts</h1>
        <p className="text-sm text-slate-600 mt-1">Where the company’s money is, what came in from outside (loans, credit, advances) and where it went.</p></div>
      <div className="flex gap-1 border-b">{([["overview", "Overview"], ["transactions", "Transactions"], ["loans", "Loans & funds"]] as const).map(([k, l]) =>
        <button key={k} onClick={() => setTab(k)} className={`px-4 py-2 text-sm font-semibold -mb-px border-b-2 ${tab === k ? "border-accent text-navy-900" : "border-transparent text-slate-500"}`}>{l}</button>)}</div>
      {tab === "overview" ? <Overview go={setTab} /> : tab === "transactions" ? <Transactions /> : <Loans />}
    </div>
  );
}

function Overview({ go }: { go: (t: "transactions" | "loans") => void }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["acc-summary"], queryFn: () => api<Sum>("/accounts-summary/") });
  const [f, setF] = useState({ name: "", kind: "bank", opening_balance: "" });
  const add = useMutation({
    mutationFn: () => api("/cash-accounts/", { method: "POST", body: JSON.stringify({ ...f, opening_balance: f.opening_balance || "0" }) }),
    onSuccess: () => { setF({ name: "", kind: "bank", opening_balance: "" }); qc.invalidateQueries(); },
  });
  const d = q.data;
  if (!d) return <p className="text-sm text-slate-500">Loading…</p>;
  const k = d.kpis, net = Number(k.net);
  return (
    <div className="space-y-5">
      <div className="grid gap-3 grid-cols-2 lg:grid-cols-4">
        <Kpi label="Cash on hand" value={ghs(k.cash)} note={`${k.accounts} account${k.accounts === 1 ? "" : "s"}`} />
        <Kpi label="Owed to lenders" value={ghs(k.owed)} note="Loans, credit, advances" tone={Number(k.owed) > 0 ? "text-red-700" : undefined} />
        <Kpi label="Net position" value={ghs(k.net)} note="Cash − owed" tone={net < 0 ? "text-red-700" : "text-emerald-700"} />
        <Kpi label="External funds received" value={ghs(k.received)} note="All time" />
      </div>
      {d.due_soon.length > 0 && <div className="bg-amber-50 border border-amber-300 rounded-lg p-3 text-sm">
        <b>Repayments due soon</b>{d.due_soon.map((x) => <div key={x.id} className="flex justify-between gap-3 mt-1"><span>{x.lender} · {x.due_date}</span>
          <span className={x.days < 0 ? "text-red-700 font-semibold" : ""}>{ghs(x.outstanding)} · {x.days < 0 ? `${-x.days}d overdue` : x.days === 0 ? "today" : `in ${x.days}d`}</span></div>)}
        <button className="text-link text-xs mt-2" onClick={() => go("loans")}>Open loans →</button></div>}
      <Panel title="Accounts" right={<button className="text-sm text-link" onClick={() => go("transactions")}>Record a transaction →</button>}>
        {!d.accounts.length ? <Empty>No accounts yet. Add your bank account, mobile money wallet or cash box below.</Empty> :
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{d.accounts.map((a) => (
            <div key={a.id} className="border border-slate-300 border-l-4 border-l-accent rounded-lg p-3 bg-white">
              <div className="flex justify-between items-baseline gap-2"><b className="truncate">{a.name}</b><span className="text-[10px] font-bold uppercase text-slate-500">{KINDS[a.kind]}</span></div>
              <div className="text-xl font-semibold text-navy-900 mt-1">{ghs(a.balance)}</div>
              <div className="flex justify-between text-xs mt-2 pt-2 border-t border-dashed"><span className="text-emerald-700">▲ {ghs(a.money_in)}</span><span className="text-red-700">▼ {ghs(a.money_out)}</span></div></div>))}</div>}
        <form className="flex flex-wrap items-end gap-2 mt-4 pt-4 border-t" onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate(); }}>
          <div className="flex-1 min-w-40"><Field label="New account"><input required className={input} placeholder="e.g. GCB Current" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field></div>
          <Field label="Type"><select className={input} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{Object.entries(KINDS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          <Field label="Opening balance"><input type="number" step="0.01" className={inputAuto + " w-36"} value={f.opening_balance} onChange={(e) => setF({ ...f, opening_balance: e.target.value })} /></Field>
          <button className={btn}>Add account</button></form><Err e={add.error} />
      </Panel>
      <div className="grid gap-5 lg:grid-cols-5">
        <div className="lg:col-span-3"><Panel title="Cash flow · last 6 months">
          <BarChart labels={d.monthly.map((m) => `${MONTHS[Number(m.month.slice(5)) - 1]} ${m.month.slice(2, 4)}`)}
            series={[{ name: "Money in", color: "#1f9d63", values: d.monthly.map((m) => Number(m.money_in)) }, { name: "Money out", color: C.profit, values: d.monthly.map((m) => Number(m.money_out)) }]} /></Panel></div>
        <div className="lg:col-span-2"><Panel title="Spending by category · 90 days">
          {d.spending.length ? <HBars color={C.profit} rows={d.spending.map((s) => ({ name: s.name, value: Number(s.value) }))} /> : <Empty>No spending recorded yet.</Empty>}</Panel></div>
      </div>
    </div>
  );
}

function Transactions() {
  const qc = useQueryClient();
  const accs = useQuery({ queryKey: ["cash-accounts"], queryFn: () => api<Acc[]>("/cash-accounts/") });
  const [flt, setFlt] = useState("");
  const [q, setQ] = useState("");
  const tx = useQuery({ queryKey: ["tx", flt], queryFn: () => api<Tx[]>(`/cash-transactions/${flt ? `?account=${flt}` : ""}`) });
  const blank = { account: "", date: today(), direction: "out", amount: "", category: "", party: "", description: "" };
  const [f, setF] = useState(blank);
  const add = useMutation({
    mutationFn: () => api("/cash-transactions/", { method: "POST", body: JSON.stringify({ ...f, account: Number(f.account) }) }),
    onSuccess: () => { setF({ ...blank, account: f.account, date: f.date }); qc.invalidateQueries(); },
  });
  const del = useMutation({ mutationFn: (id: number) => api(`/cash-transactions/${id}/`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries() });
  const set = (p: Partial<typeof f>) => setF({ ...f, ...p });
  const rows = tx.data?.filter((t) => has(q, t.category, t.party, t.description, t.account_name, t.amount, t.date)) ?? [];
  return (
    <div className="space-y-5">
      <Panel title="Record money in / out">
        {!accs.data?.length ? <Empty>Add an account on the Overview tab first.</Empty> :
          <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate(); }}>
            <Field label="Account"><select required className={input} value={f.account} onChange={(e) => set({ account: e.target.value })}><option value="">Choose…</option>{accs.data.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
            <Field label="Type"><div className="flex rounded border overflow-hidden text-sm font-semibold">{(["in", "out"] as const).map((v) =>
              <button type="button" key={v} onClick={() => set({ direction: v })} className={`flex-1 py-2 ${f.direction === v ? (v === "in" ? "bg-emerald-600 text-white" : "bg-accent text-navy-900") : "bg-white text-slate-600"}`}>{v === "in" ? "Money in" : "Money out"}</button>)}</div></Field>
            <Field label="Amount (GHS)"><input required type="number" step="0.01" min="0.01" className={input} value={f.amount} onChange={(e) => set({ amount: e.target.value })} /></Field>
            <Field label="Date"><input required type="date" className={input} value={f.date} onChange={(e) => set({ date: e.target.value })} /></Field>
            <Field label="Category"><input list="cats" className={input} value={f.category} onChange={(e) => set({ category: e.target.value })} /><datalist id="cats">{CATS.map((c) => <option key={c} value={c} />)}</datalist></Field>
            <Field label={f.direction === "in" ? "Received from" : "Paid to"}><input className={input} value={f.party} onChange={(e) => set({ party: e.target.value })} /></Field>
            <div className="sm:col-span-2"><Field label="Note"><input className={input} value={f.description} onChange={(e) => set({ description: e.target.value })} /></Field></div>
            <div className="sm:col-span-2 lg:col-span-4 flex items-center gap-3"><button className={btn}>Save transaction</button><Err e={add.error} /></div></form>}
      </Panel>
      <Panel title={`Transactions (${rows.length})`} right={<div className="flex flex-wrap gap-2 items-center"><SearchBox value={q} onChange={setQ} placeholder="Search category, party, note" /><select className="border rounded px-2 py-2 text-sm bg-white" value={flt} onChange={(e) => setFlt(e.target.value)}><option value="">All accounts</option>{accs.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></div>}>
        {!rows.length ? <Empty>{q ? "No matches." : "No transactions yet."}</Empty> : <div className="overflow-x-auto scroll-hint"><table className="text-sm">
          <thead><tr><th>Date</th><th>Account</th><th>Category</th><th>Party / note</th><th className="num">In</th><th className="num">Out</th><th></th></tr></thead>
          <tbody>{rows.map((t) => <tr key={t.id}>
            <td className="whitespace-nowrap">{t.date}</td><td>{t.account_name}</td><td>{t.category}</td>
            <td>{t.party}{t.description && <div className="text-xs text-slate-500">{t.description}</div>}</td>
            <td className="num text-emerald-700">{t.direction === "in" ? ghs(t.amount) : ""}</td><td className="num text-red-700">{t.direction === "out" ? ghs(t.amount) : ""}</td>
            <td data-label=""><button className="text-red-600" title="Delete" onClick={() => window.confirm("Delete this transaction?") && del.mutate(t.id)}>✕</button></td></tr>)}</tbody></table></div>}
      </Panel>
    </div>
  );
}

function Loans() {
  const qc = useQueryClient();
  const accs = useQuery({ queryKey: ["cash-accounts"], queryFn: () => api<Acc[]>("/cash-accounts/") });
  const loans = useQuery({ queryKey: ["loans"], queryFn: () => api<Loan[]>("/cash-loans/") });
  const blank = { lender: "", kind: "loan", principal: "", interest_rate: "0", date_taken: today(), due_date: "", account: "", purpose: "" };
  const [f, setF] = useState(blank);
  const add = useMutation({
    mutationFn: () => api("/cash-loans/", { method: "POST", body: JSON.stringify({ ...f, due_date: f.due_date || null, account: f.account ? Number(f.account) : null }) }),
    onSuccess: () => { setF(blank); qc.invalidateQueries(); },
  });
  const [q, setQ] = useState("");
  const shown = loans.data?.filter((l) => has(q, l.lender, l.purpose, l.kind, l.figures.status)) ?? [];
  const [pay, setPay] = useState<{ id: number; amount: string; account: string; date: string } | null>(null);
  const repay = useMutation({
    mutationFn: () => api(`/cash-loans/${pay!.id}/repay/`, { method: "POST", body: JSON.stringify({ amount: pay!.amount, account: Number(pay!.account), date: pay!.date }) }),
    onSuccess: () => { setPay(null); qc.invalidateQueries(); },
  });
  const del = useMutation({ mutationFn: (id: number) => api(`/cash-loans/${id}/`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries() });
  const set = (p: Partial<typeof f>) => setF({ ...f, ...p });
  return (
    <div className="space-y-5">
      <Panel title="Add a loan or external fund">
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e: FormEvent) => { e.preventDefault(); add.mutate(); }}>
          <Field label="Lender / source"><input required className={input} placeholder="e.g. GCB Bank, Supplier X" value={f.lender} onChange={(e) => set({ lender: e.target.value })} /></Field>
          <Field label="Kind"><select className={input} value={f.kind} onChange={(e) => set({ kind: e.target.value })}>{Object.entries(LOAN_KINDS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          <Field label="Amount (GHS)"><input required type="number" step="0.01" min="0.01" className={input} value={f.principal} onChange={(e) => set({ principal: e.target.value })} /></Field>
          <Field label="Interest (flat %)"><input type="number" step="0.01" min="0" className={input} value={f.interest_rate} onChange={(e) => set({ interest_rate: e.target.value })} /></Field>
          <Field label="Date received"><input required type="date" className={input} value={f.date_taken} onChange={(e) => set({ date_taken: e.target.value })} /></Field>
          <Field label="Due date"><input type="date" className={input} value={f.due_date} onChange={(e) => set({ due_date: e.target.value })} /></Field>
          <Field label="Paid into account"><select className={input} value={f.account} onChange={(e) => set({ account: e.target.value })}><option value="">Not recorded</option>{accs.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
          <Field label="Purpose"><input className={input} value={f.purpose} onChange={(e) => set({ purpose: e.target.value })} /></Field>
          <div className="sm:col-span-2 lg:col-span-4 flex items-center gap-3"><button className={btn}>Add</button><Err e={add.error} />
            <span className="text-xs text-slate-500">If an account is chosen, the cash is added to it automatically.</span></div></form>
      </Panel>
      <Panel title={`Loans & funds (${shown.length})`} right={<SearchBox value={q} onChange={setQ} placeholder="Search lender, purpose" />}>
        {!shown.length ? <Empty>{q ? "No matches." : "Nothing recorded yet."}</Empty> : <div className="space-y-3">{shown.map((l) => { const g = l.figures; return (
          <div key={l.id} className="border border-slate-300 border-l-4 border-l-accent rounded-lg bg-white">
            <div className="flex flex-wrap justify-between gap-2 p-3">
              <div><b>{l.lender}</b> <span className={`ml-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${STATUS[g.status]}`}>{g.status}</span>
                <div className="text-xs text-slate-500 mt-0.5">{LOAN_KINDS[l.kind]} · received {l.date_taken}{l.due_date ? ` · due ${l.due_date}` : ""}{l.purpose ? ` · ${l.purpose}` : ""}</div></div>
              <div className="text-right"><div className="text-[10px] font-bold uppercase text-slate-500">Outstanding</div><div className="text-lg font-semibold text-navy-900">{ghs(g.outstanding)}</div></div></div>
            {l.kind !== "capital" && <div className="px-3"><div className="h-2 bg-slate-200 rounded"><div className="h-2 bg-emerald-500 rounded" style={{ width: `${Math.min(100, g.progress)}%` }} /></div>
              <div className="flex justify-between text-xs text-slate-500 mt-1"><span>Repaid {ghs(g.repaid)}</span><span>Total to repay {ghs(g.total_due)}{Number(l.interest_rate) > 0 ? ` (incl. ${l.interest_rate}% interest)` : ""}</span></div></div>}
            <div className="flex justify-between items-center gap-2 p-3">
              {pay?.id === l.id ? <form className="flex flex-wrap items-end gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); repay.mutate(); }}>
                <input required autoFocus type="number" step="0.01" min="0.01" placeholder="Amount" className={inputAuto + " w-28"} value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} />
                <select required className={inputAuto + " w-40"} value={pay.account} onChange={(e) => setPay({ ...pay, account: e.target.value })}><option value="">Pay from…</option>{accs.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
                <input required type="date" className={inputAuto + " w-40"} value={pay.date} onChange={(e) => setPay({ ...pay, date: e.target.value })} />
                <button className={btn}>Save</button><button type="button" className="text-sm text-slate-500" onClick={() => setPay(null)}>Cancel</button><Err e={repay.error} /></form>
                : l.kind !== "capital" && g.status !== "settled" ? <button className="border rounded px-3 py-1.5 text-sm bg-white" onClick={() => setPay({ id: l.id, amount: "", account: l.account ? String(l.account) : "", date: today() })}>Record repayment</button> : <span />}
              <button className="text-xs text-red-600" onClick={() => window.confirm("Delete this record and its linked transactions?") && del.mutate(l.id)}>Delete</button></div></div>); })}</div>}
      </Panel>
    </div>
  );
}
