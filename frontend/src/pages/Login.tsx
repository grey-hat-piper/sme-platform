import { FormEvent, useState } from "react";
import { supabase } from "../lib/supabase";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) setError(error.message);
  }

  return (
    <div className="min-h-screen grid place-items-center bg-navy-900 p-4">
      <form onSubmit={submit} className="bg-white rounded-lg p-8 w-full max-w-sm space-y-4">
        <h1 className="text-xl font-semibold text-navy-900">SME Business Platform</h1>
        <input className="w-full border rounded px-3 py-2" type="email" placeholder="Email" value={email}
          onChange={(e) => setEmail(e.target.value)} required />
        <input className="w-full border rounded px-3 py-2" type="password" placeholder="Password" value={password}
          onChange={(e) => setPassword(e.target.value)} required />
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button className="w-full bg-accent text-white rounded py-2 font-medium">Sign in</button>
      </form>
    </div>
  );
}
