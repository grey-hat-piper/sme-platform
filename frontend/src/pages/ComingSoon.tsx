import { Link } from "react-router-dom";

export default function ComingSoon({ title, text }: { title: string; text: string }) {
  return (
    <div className="max-w-md mx-auto text-center bg-white border rounded-xl p-8 mt-8 border-t-4 border-t-accent">
      <div className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Coming soon</div>
      <h1 className="text-2xl font-semibold text-navy-900 mt-1">{title}</h1>
      <p className="text-sm text-slate-600 mt-3">{text}</p>
      <Link to="/" className="inline-block mt-5 text-sm font-semibold text-link">← Back to dashboard</Link>
    </div>
  );
}
