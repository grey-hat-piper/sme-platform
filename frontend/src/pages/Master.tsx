import { FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Empty, Field, Panel, SearchBox, btn, has, input } from "../components/ui";

type Row = { id: number; is_active: boolean; [k: string]: string | number | boolean };
type FieldDef = { key: string; label: string; long?: boolean; required?: boolean };

/** One simple add/edit form + list for a reference list (suppliers, products, stores). */
function Master({ title, hint, path, fields }: { title: string; hint: string; path: string; fields: FieldDef[] }) {
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["master", path], queryFn: () => api<Row[]>(`/master/${path}/`) });
  const blank = Object.fromEntries(fields.map((f) => [f.key, ""]));
  const [f, setF] = useState<Record<string, string>>(blank);
  const [editing, setEditing] = useState<number | null>(null);
  const [q, setQ] = useState("");
  const shown = list.data?.filter((r) => has(q, ...fields.map((d) => String(r[d.key] ?? "")))) ?? [];
  const done = () => { setF(blank); setEditing(null); qc.invalidateQueries({ queryKey: ["master", path] }); };
  const save = useMutation({
    mutationFn: () => api(editing ? `/master/${path}/${editing}/` : `/master/${path}/`, { method: editing ? "PUT" : "POST", body: JSON.stringify({ ...f, is_active: true }) }),
    onSuccess: done,
  });
  const remove = useMutation({
    mutationFn: (id: number) => api(`/master/${path}/${id}/`, { method: "DELETE" }).catch(() => null),
    onSuccess: done,
  });
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">{title}</h1>
      <p className="text-sm text-slate-600">{hint}</p>
      <Panel title={editing ? "Edit" : "Add new"}>
        <form onSubmit={(e: FormEvent) => { e.preventDefault(); save.mutate(); }} className="grid gap-3 sm:grid-cols-2">
          {fields.map((d) => (
            <div key={d.key} className={d.long ? "sm:col-span-2" : ""}>
              <Field label={d.label}>{d.long
                ? <textarea rows={3} className={input} value={f[d.key]} onChange={(e) => setF({ ...f, [d.key]: e.target.value })} required={d.required} />
                : <input className={input} value={f[d.key]} onChange={(e) => setF({ ...f, [d.key]: e.target.value })} required={d.required} />}</Field>
            </div>))}
          <div className="sm:col-span-2 flex gap-2 items-center">
            <button className={btn} disabled={save.isPending}>{editing ? "Save changes" : "Add"}</button>
            {editing && <button type="button" className="text-sm underline" onClick={done}>Cancel</button>}
            {save.error && <span className="text-sm text-red-600">{String(save.error)}</span>}
          </div>
        </form>
      </Panel>
      <Panel title={`All (${shown.length}${q ? ` of ${list.data?.length ?? 0}` : ""})`} right={<SearchBox value={q} onChange={setQ} placeholder={`Search ${title.toLowerCase()}`} />}>
        {!shown.length ? <Empty>{q ? "No matches." : "Nothing here yet."}</Empty> : (
          <div className="overflow-x-auto scroll-hint"><table className="w-full text-sm"><thead className="text-left text-slate-500"><tr>{fields.map((d) => <th key={d.key}>{d.label}</th>)}<th /></tr></thead>
            <tbody>{shown.map((r) => (<tr key={r.id} className="border-t align-top">
              {fields.map((d) => <td key={d.key} className="py-1.5 pr-3 max-w-md whitespace-pre-wrap">{String(r[d.key] ?? "")}</td>)}
              <td className="whitespace-nowrap space-x-3"><button className="text-link" onClick={() => { setEditing(r.id); setF(Object.fromEntries(fields.map((d) => [d.key, String(r[d.key] ?? "")]))); window.scrollTo(0, 0); }}>Edit</button>
                <button className="text-red-600" onClick={() => window.confirm("Delete? Existing sheets keep their typed values.") && remove.mutate(r.id)}>Delete</button></td></tr>))}</tbody></table></div>)}
      </Panel>
    </div>
  );
}

export const Suppliers = () => <Master title="Suppliers" path="suppliers" hint="Companies and stores you buy from. They are also the store columns on Market Prices (add them there)."
  fields={[{ key: "name", label: "Company name", required: true }, { key: "phone", label: "Phone number" }, { key: "location", label: "Location" }, { key: "notes", label: "Notes", long: true }]} />;
export const Products = () => <Master title="Products" path="products" hint="Items you supply. The full specification is what prints on the sheet."
  fields={[{ key: "name", label: "Short name", required: true }, { key: "brand", label: "Brand" }, { key: "unit", label: "Unit (e.g. LAPTOP, DESKTOP)" }, { key: "description", label: "Full item description / specification", long: true }]} />;
export const Customers = () => <Master title="Customers" path="customers" hint="Who your supply contracts are with."
  fields={[{ key: "name", label: "Customer name", required: true }, { key: "phone", label: "Phone number" }, { key: "location", label: "Location" }, { key: "notes", label: "Notes", long: true }]} />;
