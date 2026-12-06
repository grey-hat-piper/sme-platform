import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, Panel, SearchBox, btn, input } from "../components/ui";

type Row = { product_id: number; name: string; brand: string; unit: string; prices: Record<string, string>; average: string | null; count: number };
type Grid = { suppliers: { id: number; name: string }[]; rows: Row[] };
type Sup = { id: number; name: string; is_active: boolean; track_prices: boolean };

export default function MarketPrices() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["market-prices"], queryFn: () => api<Grid>("/market-prices/") });
  const [draft, setDraft] = useState<Record<number, Record<string, string>>>({});
  const [filter, setFilter] = useState("");
  const [newStore, setNewStore] = useState("");
  const [pick, setPick] = useState("");
  const sups = useQuery({ queryKey: ["master", "suppliers"], queryFn: () => api<Sup[]>("/master/suppliers/") });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["market-prices"] }); qc.invalidateQueries({ queryKey: ["master", "suppliers"] }); };
  const save = useMutation({
    mutationFn: ({ id, prices }: { id: number; prices: Record<string, string> }) => api(`/market-prices/${id}/`, { method: "PUT", body: JSON.stringify({ prices }) }),
    onSuccess: (_d, v) => { setDraft((d) => { const n = { ...d }; delete n[v.id]; return n; }); refresh(); },
  });
  const addStore = useMutation({
    mutationFn: () => pick
      ? api(`/master/suppliers/${pick}/`, { method: "PATCH", body: JSON.stringify({ track_prices: true }) })
      : api("/master/suppliers/", { method: "POST", body: JSON.stringify({ name: newStore.trim(), is_active: true, track_prices: true }) }),
    onSuccess: () => { setNewStore(""); setPick(""); refresh(); },
  });
  const rename = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => api(`/master/suppliers/${id}/`, { method: "PATCH", body: JSON.stringify({ name }) }),
    onSuccess: refresh,
  });
  const hide = useMutation({ mutationFn: (id: number) => api(`/master/suppliers/${id}/`, { method: "PATCH", body: JSON.stringify({ track_prices: false }) }), onSuccess: refresh });

  const d = q.data;
  const val = (r: Row, sid: string) => draft[r.product_id]?.[sid] ?? r.prices[sid] ?? "";
  const avg = (r: Row) => {
    const v = (d?.suppliers ?? []).map((s) => val(r, String(s.id))).filter((x) => x !== "" && !isNaN(Number(x))).map(Number);
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
  };
  const rows = d?.rows.filter((r) => `${r.name} ${r.brand}`.toLowerCase().includes(filter.toLowerCase())) ?? [];
  const commit = (r: Row) => { const p = draft[r.product_id]; if (p) save.mutate({ id: r.product_id, prices: p }); };

  return (
    <div className="space-y-6">
      <div><h1 className="text-2xl font-semibold text-navy-900">Market Prices</h1>
        <p className="text-sm text-slate-600 mt-1">What each supplier (store) charges for your products. Stores and suppliers are the same list. The average feeds the “Avg market price” column on every contract’s price sheet. Prices save when you leave a cell.</p></div>
      <div className="flex flex-wrap items-center gap-3">
        <SearchBox value={filter} onChange={setFilter} placeholder="Search products" />
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); if (pick || newStore.trim()) addStore.mutate(); }} className="flex flex-wrap gap-2">
          <select className={input + " max-w-48"} value={pick} onChange={(e) => { setPick(e.target.value); setNewStore(""); }}>
            <option value="">Add a supplier column…</option>{sups.data?.filter((x) => x.is_active && !x.track_prices).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
          {!pick && <input className={input + " max-w-48"} placeholder="…or a new supplier name" value={newStore} onChange={(e) => setNewStore(e.target.value)} />}
          <button className={btn}>Add column</button></form>
        {(save.error || addStore.error) && <span className="text-sm text-red-600">{String(save.error || addStore.error)}</span>}
      </div>
      <Panel title={`Products (${rows.length})`}>
        {!d?.suppliers.length ? <Empty>Add a supplier column first (the shop or supplier you check prices with).</Empty> : !rows.length ? <Empty>No products yet. Add products under the Products tab.</Empty> : (<>
          <div className="hidden md:block overflow-x-auto scroll-hint"><table data-grid className="text-sm min-w-full">
            <thead><tr><th className="min-w-48">Product</th>
              {d.suppliers.map((s) => <th key={s.id} className="px-1 min-w-32"><div className="flex items-center gap-1">
                <input className="w-full border rounded px-2 py-1 text-sm font-medium text-slate-700" defaultValue={s.name} onBlur={(e) => e.target.value.trim() && e.target.value !== s.name && rename.mutate({ id: s.id, name: e.target.value.trim() })} />
                <button className="text-slate-400 hover:text-red-600" title="Remove this supplier column" onClick={() => window.confirm(`Remove the "${s.name}" column? Saved prices are kept.`) && hide.mutate(s.id)}>✕</button></div></th>)}
              <th className="px-3 text-right">Average</th></tr></thead>
            <tbody>{rows.map((r) => { const a = avg(r); return (
              <tr key={r.product_id} className="border-t">
                <td><div className="font-medium">{r.name}</div><div className="text-xs text-slate-500">{[r.brand, r.unit].filter(Boolean).join(" · ")}</div></td>
                {d.suppliers.map((s) => <td key={s.id} className="px-1"><input type="number" step="0.01" min="0" className="w-full border rounded px-2 py-1.5 text-sm" value={val(r, String(s.id))}
                  onChange={(e) => setDraft({ ...draft, [r.product_id]: { ...(draft[r.product_id] ?? {}), [String(s.id)]: e.target.value } })} onBlur={() => commit(r)} /></td>)}
                <td className="px-3 text-right font-semibold whitespace-nowrap">{a === null ? "—" : ghs(a)}</td></tr>); })}</tbody></table></div>
          <div className="md:hidden space-y-3">{rows.map((r) => { const a = avg(r); return (
            <div key={r.product_id} className="border border-slate-300 border-l-4 border-l-accent rounded-lg overflow-hidden bg-white shadow-sm">
              <div className="flex justify-between items-baseline gap-2 bg-slate-100 px-3 py-2"><div><div className="font-semibold">{r.name}</div><div className="text-xs text-slate-500">{[r.brand, r.unit].filter(Boolean).join(" · ")}</div></div>
                <div className="text-right"><div className="text-[10px] font-bold uppercase text-slate-500">Average</div><b>{a === null ? "—" : ghs(a)}</b></div></div>
              <div className="grid grid-cols-2 gap-2 p-3">{d.suppliers.map((s) => <label key={s.id} className="text-[11px] font-bold uppercase tracking-wide text-slate-500 truncate">{s.name}
                <input type="number" step="0.01" min="0" className="mt-1 w-full border border-slate-300 rounded px-2 py-1.5 text-sm font-normal text-slate-900" value={val(r, String(s.id))}
                  onChange={(e) => setDraft({ ...draft, [r.product_id]: { ...(draft[r.product_id] ?? {}), [String(s.id)]: e.target.value } })} onBlur={() => commit(r)} /></label>)}</div></div>); })}</div></>)}
      </Panel>
    </div>
  );
}
