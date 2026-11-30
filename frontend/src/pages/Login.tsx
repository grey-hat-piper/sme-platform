import { FormEvent, useState } from "react";
import { login } from "../lib/api";

export default function Login({ onDone }: { onDone: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try { await login(code); onDone(); } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  return (
    <div className="min-h-screen grid place-items-center bg-navy-900 p-4">
      <form onSubmit={submit} className="bg-white rounded-lg p-8 w-full max-w-sm space-y-4">
        <h1 className="text-xl font-semibold text-navy-900">SME Business Platform</h1>
        <input className="w-full border rounded px-3 py-2" type="password" placeholder="Passcode" autoFocus
          value={code} onChange={(e) => setCode(e.target.value)} required />
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button disabled={busy} className="w-full bg-accent text-white rounded py-2 font-medium disabled:opacity-50">Unlock</button>
      </form>
    </div>
  );
}
