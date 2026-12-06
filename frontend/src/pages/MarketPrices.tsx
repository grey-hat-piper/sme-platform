import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Empty, SearchBox, btn, has, input, inputAuto } from "../components/ui";

type Entry = { supplier_id: number; name: string; price: string };
type Row = { product_id: number; name: string; brand: string; unit: string; entries: Entry[]; average: string | null; min: string | null; max: string | null; count: number };
type Sup = { id: number; name: string; is_active: boolean };

export default function MarketPrices() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["market-prices"], queryFn: () => api<{ rows: Row[] }>("/market-prices/") });
  const sups = useQuery({ queryKey: ["master", "suppliers"], queryFn: () => api<Sup[]>("/master/suppliers/") });
  const [filter, setFilter] = useState("");
  const [openIds, setOpenIds] = useState<number[]>([]);
  const toggle = (id: number) => setOpenIds((o) => (o.includes(id) ? o.filter((x) => x !== id) : [...o, id]));
  const put = useMutation({
    mutationFn: ({ id, prices }: { id: number; prices: Record<string, string | null> }) => api(`/market-prices/${id}/`, { method: "PUT", body: JSON.stringify({ prices }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["market-prices"] }),
  });
  const newSupplier = useMutation({
    mutationFn: (name: string) => api<Sup>("/master/suppliers/", { method: "POST", body: JSON.stringify({ name, is_active: true }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["master", "suppliers"] }),
  });
  const rows = q.data?.rows.filter((r) => has(filter, r.name, r.brand, r.unit, ...r.entries.map((e) => e.name))) ?? [];
  const err = put.error || newSupplier.error;

  return (
    <div className="space-y-5">
      <div><h1 className="text-2xl font-semibold text-navy-900">Market Prices</h1>
        <p className="text-sm text-slate-600 mt-1">Tap a product to record what each supplier (store) charges. The average, lowest and highest prices update as you type; the average feeds every contract’s price sheet.</p></div>
      <div className="flex flex-wrap items-center gap-3"><SearchBox value={filter} onChange={setFilter} placeholder="Search products or suppliers" />
        {err && <span className="text-sm text-red-600">{String(err)}</span>}</div>
      {!q.data ? <p className="text-sm text-slate-500">Loading…</p> : !rows.length ? <Empty>{filter ? "No matches." : "No products yet. Add products under the Products tab."}</Empty> : (
        <div className="grid gap-3 md:grid-cols-2 items-start">{rows.map((r) => (
          <Card key={r.product_id} row={r} open={openIds.includes(r.product_id)} onToggle={() => toggle(r.product_id)} suppliers={sups.data ?? []}
            setPrice={(sid, v) => put.mutate({ id: r.product_id, prices: { [sid]: v } })}
            addSupplier={async (name) => { const s = await newSupplier.mutateAsync(name); return s.id; }} />))}</div>)}
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: string | null; tone?: string }) {
  return <div className="text-center"><div className="text-[10px] font-bold uppercase tracking-wide text-slate-500">{label}</div><div className={`text-sm font-semibold ${tone ?? "text-navy-900"}`}>{value === null ? "—" : ghs(value)}</div></div>;
}

function Card({ row: r, open, onToggle, suppliers, setPrice, addSupplier }: {
  row: Row; open: boolean; onToggle: () => void; suppliers: Sup[]; setPrice: (supplierId: string, value: string | null) => void; addSupplier: (name: string) => Promise<number>;
}) {
  const [pick, setPick] = useState("");
  const [name, setName] = useState("");
  const [price, setP] = useState("");
  const used = new Set(r.entries.map((e) => e.supplier_id));
  const free = suppliers.filter((s) => s.is_active && !used.has(s.id));
  const add = async () => {
    if (!price || !((pick && pick !== "new") || name.trim())) return;
    const sid = pick && pick !== "new" ? pick : String(await addSupplier(name.trim()));
    setPrice(sid, price); setPick(""); setName(""); setP("");
  };
  return (
    <div className="bg-white border border-slate-300 border-l-4 border-l-accent rounded-lg overflow-hidden shadow-sm">
      <button type="button" onClick={onToggle} aria-expanded={open} className="w-full text-left p-3 hover:bg-orange-50">
        <div className="flex justify-between items-start gap-2"><div className="min-w-0"><div className="font-semibold text-navy-900 break-words">{r.name}</div>
          <div className="text-xs text-slate-500">{[r.brand, r.unit].filter(Boolean).join(" · ") || "—"} · {r.count} supplier{r.count === 1 ? "" : "s"}</div></div>
          <span className={`text-slate-400 transition-transform ${open ? "rotate-90" : ""}`}>▸</span></div>
        <div className="grid grid-cols-3 gap-2 mt-3 bg-slate-50 border rounded divide-x py-1.5">
          <Stat label="Lowest" value={r.min} tone="text-emerald-700" /><Stat label="Average" value={r.average} /><Stat label="Highest" value={r.max} tone="text-orange-700" /></div>
      </button>
      {open && <div className="border-t p-3 space-y-2 bg-slate-50/50">
        {!r.entries.length && <p className="text-sm text-slate-500">No suppliers yet. Add the first one below.</p>}
        {r.entries.map((e) => (
          <div key={e.supplier_id} className="flex flex-wrap items-center gap-2">
            <div className="flex-1 basis-40 min-w-0 text-sm break-words">{e.name}{r.count > 1 && e.price === r.min && <span className="ml-2 text-[10px] font-bold uppercase text-emerald-700">lowest</span>}
              {r.count > 1 && e.price === r.max && <span className="ml-2 text-[10px] font-bold uppercase text-orange-700">highest</span>}</div>
            <input key={e.price} type="number" step="0.01" min="0" className={inputAuto + " w-32 shrink-0"} defaultValue={e.price} aria-label={`${e.name} price`}
              onBlur={(ev) => { const v = ev.target.value.trim(); if (v !== "" && Number(v) !== Number(e.price)) setPrice(String(e.supplier_id), v); }} />
            <button className="text-slate-400 hover:text-red-600 px-1" title="Remove this supplier's price" onClick={() => setPrice(String(e.supplier_id), null)}>✕</button></div>))}
        <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-dashed">
          <select className={input + " flex-1 min-w-36"} value={pick} onChange={(ev) => setPick(ev.target.value)}>
            <option value="">Add supplier…</option>{free.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}<option value="new">+ New supplier…</option></select>
          {pick === "new" && <input className={input + " flex-1 min-w-36"} placeholder="Supplier name" value={name} onChange={(ev) => setName(ev.target.value)} />}
          <input type="number" step="0.01" min="0" className={inputAuto + " w-28"} placeholder="Price" value={price} onChange={(ev) => setP(ev.target.value)} onKeyDown={(ev) => ev.key === "Enter" && add()} />
          <button className={btn} onClick={add}>Add</button></div>
      </div>}
    </div>
  );
}
