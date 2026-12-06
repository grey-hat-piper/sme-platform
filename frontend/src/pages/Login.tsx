import { FormEvent, useState } from "react";
import { login } from "../lib/api";
import { BRAND } from "../components/brand";

export default function Login({ onDone }: { onDone: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try { await login(code); onDone(); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  return (
    <div className="min-h-screen grid place-items-center bg-navy-900 p-4">
      <form onSubmit={submit} className="bg-white rounded-lg p-8 w-full max-w-sm space-y-4">
        <div className="text-center">
          <img src="/truck-on-light.png" alt="s.m.e" className="w-48 mx-auto" />
          <h1 className="text-base font-medium text-navy-900 mt-3">{BRAND.name}</h1>
          <p className="text-xs italic text-slate-500 mt-1">{BRAND.tagline}</p>
        </div>
        <div className="relative">
          <input className="w-full border rounded px-3 py-2 pr-16" type={show ? "text" : "password"} placeholder="Passcode" autoFocus autoComplete="current-password"
            value={code} onChange={(e) => setCode(e.target.value)} required />
          <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide passcode" : "Show passcode"} aria-pressed={show}
            className="absolute right-2 top-1/2 -translate-y-1/2 text-xs font-semibold text-link px-2 py-1">{show ? "Hide" : "Show"}</button>
        </div>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button disabled={busy} className="w-full bg-accent text-navy-900 rounded py-2 font-semibold disabled:opacity-50">Unlock</button>
        <p className="text-[11px] text-center text-slate-400">{BRAND.phone} · {BRAND.address}</p>
      </form>
    </div>
  );
}
