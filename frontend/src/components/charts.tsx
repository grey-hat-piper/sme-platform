import { ghs } from "../lib/api";

export const C = { sale: "#25323b", cost: "#9aa7b1", profit: "#f4811f" };
export const STATUS_COLOR: Record<string, string> = { quoting: "#94a3b8", purchased: "#3b82f6", delivered: "#f59e0b", paid: "#1f9d63" };
const short = (v: number) => (Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(1) + "M" : Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(1) + "k" : String(Math.round(v)));

type Series = { name: string; color: string; values: number[] };

/** Grouped vertical bars; scales to its container (SVG viewBox). */
export function BarChart({ labels, series }: { labels: string[]; series: Series[] }) {
  const W = 640, H = 240, L = 44, B = 28, T = 10;
  const max = Math.max(1, ...series.flatMap((s) => s.values));
  const step = (W - L) / Math.max(labels.length, 1);
  const bw = Math.min(28, (step * 0.7) / series.length);
  const y = (v: number) => T + (H - T - B) * (1 - v / max);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((p) => p * max);
  return (
    <div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs mb-2">{series.map((s) => <span key={s.name} className="flex items-center gap-1"><i className="w-3 h-3 rounded-sm inline-block" style={{ background: s.color }} />{s.name}</span>)}</div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img" aria-label="Monthly sales chart">
        {ticks.map((t) => (<g key={t}><line x1={L} x2={W} y1={y(t)} y2={y(t)} stroke="#e2e8f0" /><text x={L - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#64748b">{short(t)}</text></g>))}
        {labels.map((l, i) => {
          const x0 = L + i * step + (step - bw * series.length) / 2;
          return (<g key={l}>
            {series.map((s, k) => <rect key={s.name} x={x0 + k * bw} y={y(Math.max(s.values[i], 0))} width={bw - 2} height={H - B - y(Math.max(s.values[i], 0))} rx="2" fill={s.color}><title>{`${l} · ${s.name}: ${ghs(s.values[i])}`}</title></rect>)}
            <text x={L + i * step + step / 2} y={H - 8} textAnchor="middle" fontSize="11" fill="#64748b">{l}</text></g>);
        })}
      </svg>
    </div>
  );
}

/** Horizontal ranked bars with value labels (HTML so long names wrap on phones). */
export function HBars({ rows, color = C.sale, fmt = ghs }: { rows: { name: string; value: number; note?: string }[]; color?: string; fmt?: (n: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul className="space-y-2.5">{rows.map((r) => (
      <li key={r.name}><div className="flex justify-between gap-3 text-sm"><span className="truncate min-w-0" title={r.name}>{r.name}{r.note && <span className="text-slate-400"> · {r.note}</span>}</span><span className="font-medium whitespace-nowrap">{fmt(r.value)}</span></div>
        <div className="h-2 bg-slate-100 rounded mt-1"><div className="h-2 rounded" style={{ width: `${Math.max((r.value / max) * 100, 1.5)}%`, background: color }} /></div></li>))}</ul>
  );
}

/** Donut with centre label and legend. */
export function Donut({ parts, centre }: { parts: { name: string; value: number; color: string; note?: string }[]; centre: string }) {
  const total = parts.reduce((t, p) => t + p.value, 0);
  const R = 52, CIRC = 2 * Math.PI * R;
  let acc = 0;
  return (
    <div className="flex flex-wrap items-center gap-4 sm:gap-6">
      <svg viewBox="0 0 140 140" className="w-36 h-36 shrink-0" role="img" aria-label="Sales by status">
        <circle cx="70" cy="70" r={R} fill="none" stroke="#f1f5f9" strokeWidth="18" />
        {total > 0 && parts.map((p) => { const len = (p.value / total) * CIRC; const el = (
          <circle key={p.name} cx="70" cy="70" r={R} fill="none" stroke={p.color} strokeWidth="18" strokeDasharray={`${len} ${CIRC - len}`} strokeDashoffset={-acc} transform="rotate(-90 70 70)"><title>{`${p.name}: ${ghs(p.value)}`}</title></circle>); acc += len; return el; })}
        <text x="70" y="66" textAnchor="middle" fontSize="11" fill="#64748b">Total</text><text x="70" y="84" textAnchor="middle" fontSize="14" fontWeight="600" fill="#0b1f3a">{centre}</text>
      </svg>
      <ul className="space-y-1.5 text-sm">{parts.map((p) => (
        <li key={p.name} className="flex items-center gap-2"><i className="w-3 h-3 rounded-sm inline-block" style={{ background: p.color }} /><span className="capitalize w-20 shrink-0">{p.name}</span>
          <span className="font-medium">{ghs(p.value)}</span>{p.note && <span className="text-slate-400 text-xs">{p.note}</span>}</li>))}</ul>
    </div>
  );
}
