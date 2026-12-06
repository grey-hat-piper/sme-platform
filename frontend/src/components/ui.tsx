import { ReactNode } from "react";

const inputBase = "border rounded px-3 py-2 text-sm bg-white";
export const input = inputBase + " w-full";
/** Same look, but sized by the caller (adding w-* to `input` loses to its w-full). */
export const inputAuto = inputBase;
export const btn = "bg-accent text-navy-900 hover:brightness-95 rounded px-4 py-2 text-sm font-semibold disabled:opacity-50";

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="text-slate-600">{label}</span>
      <div className="mt-1">{children}</div>
    </label>
  );
}

export function Panel({ title, children, right }: { title: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="bg-white rounded-lg border p-3 sm:p-4 min-w-0">
      <div className="flex flex-wrap justify-between items-center gap-2 mb-3">
        <h2 className="font-semibold text-navy-900">{title}</h2>{right}
      </div>
      {children}
    </section>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="text-sm text-slate-500">{children}</p>;

/** Search box with a clear button. Filtering is done by the page. */
export function SearchBox({ value, onChange, placeholder = "Search…" }: { value: string; onChange: (v: string) => void; placeholder?: string }) {
  return (
    <div className="relative w-full max-w-xs">
      <svg viewBox="0 0 24 24" className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
      <input type="search" className={input + " pl-9 pr-8"} placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
      {value && <button type="button" aria-label="Clear search" className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 px-1" onClick={() => onChange("")}>✕</button>}
    </div>
  );
}
export const has = (q: string, ...parts: (string | number | null | undefined)[]) => parts.join(" ").toLowerCase().includes(q.trim().toLowerCase());
