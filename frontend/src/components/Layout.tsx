import { ReactNode, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { setToken } from "../lib/api";
import { FEATURES } from "./features";
import { BRAND } from "./brand";

const I = (d: string) => (
  <svg viewBox="0 0 24 24" className="w-5 h-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
);
const ICON = {
  dashboard: I("M4 20V10M10 20V4M16 20v-7M22 20H2"),
  contracts: I("M7 3h8l4 4v14H7zM15 3v4h4M10 12h6M10 16h6"),
  customers: I("M16 19v-1a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v1M10 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM20 19v-1a3 3 0 0 0-2-2.8M16 5.2a3 3 0 0 1 0 5.6"),
  products: I("M21 8l-9-5-9 5 9 5 9-5zM3 8v8l9 5 9-5V8M12 13v8"),
  suppliers: I("M3 7h11v9H3zM14 10h4l3 3v3h-7M7 19a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM17 19a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3z"),
  stores: I("M4 9l1-5h14l1 5M4 9v11h16V9M4 9h16M9 20v-6h6v6"),
  accounts: I("M3 7h18v12H3zM3 7l2-3h14l2 3M16 13h2"),
  history: I("M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 7v5l3 2"),
};
const NAV: [string, string, ReactNode][] = [
  ["Dashboard", "/", ICON.dashboard], ["Accounts", "/accounts", ICON.accounts], ["Contracts", "/contracts", ICON.contracts], ["Customers", "/customers", ICON.customers], ["Products", "/products", ICON.products],
  ["Suppliers", "/suppliers", ICON.suppliers], ["Market Prices", "/market-prices", ICON.stores], ["Price History", "/items", ICON.history],
];

// Tablets (768-1023px) start with the icon rail so content gets the room; an explicit choice is remembered.
const read = () => { try { const v = localStorage.getItem("sme_nav_collapsed"); return v === null ? window.innerWidth < 1024 : v === "1"; } catch { return false; } };

export default function Layout() {
  const [collapsed, setCollapsed] = useState(read);   // desktop: icons only
  const [drawer, setDrawer] = useState(false);        // mobile: slide-in menu
  const { pathname } = useLocation();
  useEffect(() => setDrawer(false), [pathname]);
  // Mobile card mode: label every cell of plain tables with its column header (CSS stacks them at <768px)
  useEffect(() => {
    const apply = () => document.querySelectorAll<HTMLTableElement>("table:not([data-grid])").forEach((t) => {
      const heads = Array.from(t.querySelectorAll(":scope > thead th")).map((h) => (h.textContent ?? "").trim());
      if (!heads.length) return;
      t.classList.add("cards");
      t.querySelectorAll(":scope > tbody > tr").forEach((tr) => { let c = 0; Array.from(tr.children).forEach((td) => {
        const el = td as HTMLTableCellElement; if (!el.hasAttribute("data-label")) el.setAttribute("data-label", heads[c] ?? "");
        c += el.colSpan || 1; }); });
    });
    apply(); let t = 0;
    const mo = new MutationObserver(() => { window.clearTimeout(t); t = window.setTimeout(() => { mo.disconnect(); apply(); mo.observe(document.body, { childList: true, subtree: true }); }, 50); });
    mo.observe(document.body, { childList: true, subtree: true });
    return () => { mo.disconnect(); window.clearTimeout(t); };
  }, []);
  const toggleNav = () => { const v = !collapsed; setCollapsed(v); try { localStorage.setItem("sme_nav_collapsed", v ? "1" : "0"); } catch { /* ignore */ } };
  useEffect(() => { const f = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(false); window.addEventListener("keydown", f); return () => window.removeEventListener("keydown", f); }, []);

  const title = NAV.find(([, to]) => (to === "/" ? pathname === "/" : pathname.startsWith(to)))?.[0] ?? "Strategic Merchants";
  const menuBtn = "p-2 rounded hover:bg-slate-200 text-slate-700";

  return (
    <div className="min-h-dvh md:flex">
      {drawer && <div className="fixed inset-0 bg-black/40 z-30 md:hidden" onClick={() => setDrawer(false)} />}
      <aside className={`fixed inset-y-0 left-0 z-40 flex flex-col bg-navy-900 text-slate-200 transition-all duration-200 md:sticky md:top-0 md:h-dvh md:translate-x-0
        ${drawer ? "translate-x-0" : "-translate-x-full"} w-64 ${collapsed ? "md:w-16" : "md:w-60"}`}>
        <div className={`shrink-0 border-b border-white/10 px-4 pb-3 ${collapsed ? "md:px-2 md:flex md:justify-center" : ""}`} style={{ paddingTop: "max(0.75rem, env(safe-area-inset-top))" }}>
          <img src="/truck-on-dark.png" alt="s.m.e" width={539} height={288} className={`block h-auto w-36 max-w-full ${collapsed ? "md:hidden" : ""}`} />
          {collapsed && <img src="/icon-192.png" alt="s.m.e" className="hidden md:block w-10 h-10 rounded" />}
          <div className={`mt-2 leading-tight ${collapsed ? "md:hidden" : ""}`}><div className="text-white font-semibold text-xs">Strategic Merchants Enterprise</div></div>
        </div>
        <nav className="flex-1 overflow-y-auto p-2 space-y-1">
          {NAV.map(([label, to, icon]) => (
            <NavLink key={to} to={to} end={to === "/"} title={label}
              className={({ isActive }) => `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm ${collapsed ? "md:justify-center md:px-0" : ""} ${isActive ? "bg-navy-700 text-white shadow-[inset_3px_0_0_#f4811f]" : "hover:bg-navy-800"}`}>
              {icon}<span className={collapsed ? "md:hidden" : ""}>{label}</span>{label === "Accounts" && !FEATURES.accounts && <span className={`ml-auto text-[9px] font-bold uppercase tracking-wide bg-white/10 text-slate-300 rounded px-1.5 py-0.5 ${collapsed ? "md:hidden" : ""}`}>Soon</span>}
            </NavLink>
          ))}
        </nav>
        <div className={`px-4 py-2 text-[10px] leading-snug text-slate-400 border-t border-white/10 ${collapsed ? "md:hidden" : ""}`}>{BRAND.tagline}<br />{BRAND.phone}</div>
        <div className="p-2 border-t border-white/10 space-y-1" style={{ paddingBottom: "max(0.5rem, env(safe-area-inset-bottom))" }}>
          <button onClick={() => { setToken(null); window.location.reload(); }} title="Sign out"
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm hover:bg-navy-800 ${collapsed ? "md:justify-center md:px-0" : ""}`}>
            {I("M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9")}<span className={collapsed ? "md:hidden" : ""}>Sign out</span>
          </button>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-20 h-14 bg-white/90 backdrop-blur border-b flex items-center gap-2 px-3 md:px-6" style={{ paddingTop: "env(safe-area-inset-top)", height: "calc(3.5rem + env(safe-area-inset-top))" }}>
          <button className={menuBtn + " md:hidden"} aria-label="Open menu" onClick={() => setDrawer(true)}>{I("M4 6h16M4 12h16M4 18h16")}</button>
          <button className={menuBtn + " hidden md:block"} aria-label="Collapse or expand menu" onClick={toggleNav}>{I("M4 6h16M4 12h10M4 18h16")}</button>
          <h2 className="font-semibold text-navy-900 truncate">{title}</h2>
        </header>
        <main className="flex-1 p-3 sm:p-5 md:p-8" style={{ paddingBottom: "max(1rem, env(safe-area-inset-bottom))" }}><Outlet /></main>
      </div>
    </div>
  );
}
