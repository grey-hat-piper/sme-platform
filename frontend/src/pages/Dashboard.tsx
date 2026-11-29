import { useQuery } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";

type Line = { label: string; amount: string; derivation: string };
type Section = { total: string; lines: Line[] };
type Position = {
  assets: Section; liabilities: Section; equity: Section;
  available_cash: string; net_financial_position: string; opening_position_approved: boolean; notes: string[];
};

function Card({ title, value, hint }: { title: string; value: string; hint?: string }) {
  return (
    <div className="bg-white rounded-lg border p-4">
      <div className="text-xs uppercase tracking-wide text-slate-500">{title}</div>
      <div className="text-2xl font-semibold text-navy-900 mt-1">{ghs(value)}</div>
      {hint && <div className="text-xs text-slate-500 mt-1">{hint}</div>}
    </div>
  );
}

function SectionTable({ title, s }: { title: string; s: Section }) {
  return (
    <div className="bg-white rounded-lg border p-4">
      <div className="flex justify-between font-semibold text-navy-900 mb-2"><span>{title}</span><span>{ghs(s.total)}</span></div>
      <table className="w-full text-sm">
        <tbody>
          {s.lines.map((l) => (
            <tr key={l.label} className="border-t" title={l.derivation}>
              <td className="py-1.5">{l.label}</td><td className="py-1.5 text-right tabular-nums">{ghs(l.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Dashboard() {
  const { data, error, isLoading } = useQuery({ queryKey: ["position"], queryFn: () => api<Position>("/financial-position/") });
  if (isLoading) return <p>Loading…</p>;
  if (error || !data) return <p className="text-red-600">Could not load financial position: {String(error)}</p>;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-navy-900">Financial Position</h1>
      {!data.opening_position_approved && (
        <div className="bg-amber-50 border border-amber-300 rounded p-3 text-sm">
          Opening position not yet approved — figures are provisional.
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card title="Total assets" value={data.assets.total} />
        <Card title="Total liabilities" value={data.liabilities.total} />
        <Card title="Net financial position" value={data.net_financial_position} hint="Assets − liabilities" />
        <Card title="Available cash" value={data.available_cash} hint="Cash held, not profit" />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <SectionTable title="Assets" s={data.assets} />
        <SectionTable title="Liabilities" s={data.liabilities} />
        <SectionTable title="Owner's equity" s={data.equity} />
      </div>
      <ul className="text-xs text-slate-500 list-disc pl-5">{data.notes.map((n) => <li key={n}>{n}</li>)}</ul>
    </div>
  );
}
