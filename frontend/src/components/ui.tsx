import { ReactNode } from "react";

export const input = "w-full border rounded px-3 py-2 text-sm bg-white";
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
    <section className="bg-white rounded-lg border p-4">
      <div className="flex justify-between items-center mb-3">
        <h2 className="font-semibold text-navy-900">{title}</h2>{right}
      </div>
      {children}
    </section>
  );
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="text-sm text-slate-500">{children}</p>;
