import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Field, Panel, btn, input } from "./../components/ui";
import ContractPayments from "./ContractPayments";
import { FEATURES } from "../components/features";
import PriceSheetEditor from "./PriceSheetEditor";
import { SC, STAGES, STAGE_STYLE, overdue } from "./SupplyContracts";

export default function SupplyContractDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["supply-contract", id], queryFn: () => api<SC>(`/supply-contracts/${id}/`) });
  const customers = useQuery({ queryKey: ["master", "customers"], queryFn: () => api<{ id: number; name: string }[]>("/master/customers/") });
  const [c, setC] = useState<SC | null>(null);
  const [dirty, setDirty] = useState(false);
  useEffect(() => { if (q.data) { setC(q.data); setDirty(false); } }, [q.data]);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["supply-contract", id] }); qc.invalidateQueries({ queryKey: ["supply-contracts"] }); };
  const save = useMutation({
    mutationFn: (d: SC) => api<SC>(`/supply-contracts/${id}/`, { method: "PUT", body: JSON.stringify({ ...d, customer: d.customer || null, contract_date: d.contract_date || null,
      delivery_date: d.delivery_date || null, purchased_date: d.purchased_date || null, delivered_date: d.delivered_date || null, paid_date: d.paid_date || null }) }),
    onSuccess: (d) => { setC(d); setDirty(false); qc.setQueryData(["supply-contract", id], d); refresh(); },
  });
  const del = useMutation({ mutationFn: () => api(`/supply-contracts/${id}/`, { method: "DELETE" }).catch(() => null), onSuccess: () => { refresh(); nav("/contracts"); } });
  if (!c) return <p className="text-sm text-slate-500">Loading…</p>;
  const edit = (p: Partial<SC>) => { setC({ ...c, ...p }); setDirty(true); };
  const t = c.summary.totals;
  const kpi: [string, string][] = t ? [["Total cost (buying + transport)", t.total_buying], ["Total to Director", t.total_director], ["Total sale", t.total_sale], ["Profit", t.profit],
    ["Withholding", t.withholding], ["Expected payment (sale + VAT − withholding)", t.expected_payment], ["Shared to departments", t.shared_to_departments]] : [];
  const dateField = (k: "purchased_date" | "delivered_date" | "paid_date") => c[k];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <Link to="/contracts" className="text-sm text-link">← All contracts</Link>
        <div className="flex items-center gap-2"><span className="text-xs text-slate-500">{dirty ? "Unsaved changes" : "Saved"}</span>
          <button className={btn} disabled={!dirty || save.isPending} onClick={() => save.mutate(c)}>Save details</button></div>
      </div>
      {save.error && <p className="text-sm text-red-600">{String(save.error)}</p>}
      <div className="flex flex-wrap items-center gap-3"><h1 className="text-2xl font-semibold text-navy-900">{c.reference}</h1>
        <span className={`px-2 py-0.5 rounded text-xs capitalize ${STAGE_STYLE[c.status]}`}>{c.status}</span>
        {overdue(c) && <span className="px-2 py-0.5 rounded text-xs bg-red-100 text-red-800">Delivery overdue</span>}</div>

      <Panel title="General details">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="lg:col-span-2"><Field label="Contract title"><input className={input} value={c.title} onChange={(e) => edit({ title: e.target.value })} /></Field></div>
          <Field label="Customer"><select className={input} value={c.customer ?? ""} onChange={(e) => edit({ customer: e.target.value ? Number(e.target.value) : null })}><option value="">—</option>
            {customers.data?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
          <Field label="Delivery location"><input className={input} value={c.delivery_location} onChange={(e) => edit({ delivery_location: e.target.value })} /></Field>
          <Field label="Contract date"><input type="date" className={input} value={c.contract_date ?? ""} onChange={(e) => edit({ contract_date: e.target.value })} /></Field>
          <Field label="Delivery deadline"><input type="date" className={input} value={c.delivery_date ?? ""} onChange={(e) => edit({ delivery_date: e.target.value })} /></Field>
          <div className="lg:col-span-2"><Field label="Notes"><input className={input} value={c.notes} onChange={(e) => edit({ notes: e.target.value })} /></Field></div>
        </div>
        <div className="mt-4"><p className="text-xs text-slate-500 mb-2">Progress (moving forward stamps today’s date; you can correct it)</p>
          <div className="grid gap-2 sm:grid-cols-4">{STAGES.map((s, i) => { const done = STAGES.indexOf(c.status) >= i; return (
            <div key={s} className={`border rounded-lg p-3 ${done ? "bg-white" : "bg-slate-50 opacity-70"}`}>
              <button type="button" className={`px-2 py-0.5 rounded text-xs capitalize ${done ? STAGE_STYLE[s] : "bg-slate-200"}`} onClick={() => edit({ status: s })}>{s}</button>
              {i > 0 && <input type="date" className={input + " mt-2"} value={dateField(`${s}_date` as "paid_date") ?? ""} onChange={(e) => edit({ [`${s}_date`]: e.target.value } as Partial<SC>)} />}
            </div>); })}</div></div>
      </Panel>
      {FEATURES.accounts && <ContractPayments id={c.id} />}

      {t && <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">{kpi.map(([l, v]) => <div key={l} className="bg-white border rounded-lg p-3"><p className="text-xs text-slate-500">{l}</p><p className="font-semibold text-navy-900">{ghs(v)}</p></div>)}</div>}

      {c.summary.sheet_id && <PriceSheetEditor sheetId={String(c.summary.sheet_id)} onSaved={refresh} />}
      <button className="text-sm text-red-600" onClick={() => window.confirm("Delete this contract and its price sheet?") && del.mutate()}>Delete this contract</button>
    </div>
  );
}
