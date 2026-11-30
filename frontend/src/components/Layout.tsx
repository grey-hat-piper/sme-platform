import { NavLink, Outlet } from "react-router-dom";
import { supabase } from "../lib/supabase";

// Navigation from PRD s.22. `ready` marks what exists in the current phase.
const NAV: [string, string, boolean][] = [
  ["Dashboard", "/", true], ["Financial Position", "/financial-position", false],
  ["Cash Book", "/cash-book", true], ["Contracts", "/contracts", true], ["Customers", "/customers", true],
  ["Price Comparison", "/price-comparison", true], ["Procurement", "/procurement", true], ["Suppliers", "/suppliers", true], ["Deliveries", "/deliveries", true],
  ["Invoices", "/invoices", false], ["Customer Payments", "/customer-payments", false],
  ["Supplier Payments", "/supplier-payments", false], ["Expenses", "/expenses", false],
  ["Loans & Funding", "/loans-funding", false], ["Reports", "/reports", false],
  ["Import Centre", "/import", false], ["Documents", "/documents", false], ["Settings", "/settings", false],
];

export default function Layout({ email }: { email: string }) {
  return (
    <div className="min-h-screen md:flex">
      <aside className="bg-navy-900 text-slate-200 md:w-60 md:min-h-screen p-4">
        <div className="text-white font-semibold text-lg mb-1">Strategic Merchants</div>
        <div className="text-xs text-slate-400 mb-4">Enterprise</div>
        <nav className="flex md:flex-col gap-1 overflow-x-auto">
          {NAV.map(([label, to, ready]) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) =>
                `px-3 py-2 rounded text-sm whitespace-nowrap ${isActive ? "bg-navy-700 text-white" : "hover:bg-navy-800"} ${ready ? "" : "opacity-50"}`}>
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-6 text-xs text-slate-400 break-all">{email}</div>
        <button onClick={() => supabase.auth.signOut()} className="mt-2 text-xs underline">Sign out</button>
      </aside>
      <main className="flex-1 p-4 md:p-8"><Outlet /></main>
    </div>
  );
}
