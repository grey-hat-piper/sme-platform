const API = "/api"; // same-origin: Vercel routes /api/* to Django; Vite proxies it locally
const KEY = "sme_token";

export const getToken = () => { try { return sessionStorage.getItem(KEY); } catch { return null; } };
export const setToken = (t: string | null) => {
  try { t ? sessionStorage.setItem(KEY, t) : sessionStorage.removeItem(KEY); } catch { /* storage unavailable */ }
};

export async function login(passcode: string): Promise<void> {
  const res = await fetch(`${API}/auth/login/`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ passcode }) });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(res.status === 429 ? "Too many attempts. Wait a minute." : body.detail ?? "Login failed");
  setToken(body.token);
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}), ...init.headers },
  });
  if (res.status === 401) { setToken(null); window.location.reload(); }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? JSON.stringify(body) ?? res.statusText);
  }
  return res.json();
}

export const ghs = (v: string | number) =>
  new Intl.NumberFormat("en-GH", { style: "currency", currency: "GHS" }).format(Number(v));

/** Download a file from the API (needs the auth header, so a plain link will not work). */
export async function download(path: string, filename: string) {
  const token = getToken();
  const res = await fetch(`${API}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new Error("Download failed");
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  a.click();
  URL.revokeObjectURL(url);
}

export async function upload<T>(path: string, file: File): Promise<T> {
  const token = getToken();
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(`${API}${path}`, { method: "POST", body: fd, headers: token ? { Authorization: `Bearer ${token}` } : {} });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.detail ?? "Upload failed");
  return body;
}
