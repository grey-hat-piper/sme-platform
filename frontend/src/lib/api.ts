import { supabase } from "./supabase";

// Same-origin: on Vercel, /api/* is rewritten to the Django service; locally Vite proxies it.
const API = "/api";

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? JSON.stringify(body) ?? res.statusText);
  }
  return res.json();
}

export const ghs = (v: string | number) =>
  new Intl.NumberFormat("en-GH", { style: "currency", currency: "GHS" }).format(Number(v));
