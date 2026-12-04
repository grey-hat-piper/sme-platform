import { useQuery } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";
import { Panel } from "../components/ui";

type P = { basis: string; basis_note: string; revenue: string; direct_procurement_cost: string; gross_profit: string; gross_margin_pct: string | null;
  operating_expenses: Record<string, string>; operating_expenses_total: string; financing_costs: { total: string }; net_profit: string; net_margin_pct: string | null;
  balances: { outstanding_receivable: string; outstanding_supplier_payments: string }; tax: { vat_collected_on_invoices: string; withholding_deducted_by_customer: string; note: string };
  profit_share: { contractor_amount: string; departments: { name: string; pct: string; amount: string }[] } | null };

export default function ContractProfit({ id }: { id: string }) {
  const q = useQuery({ queryKey: ["profit", id], queryFn: () => api<P>(`/contracts/${id}/profitability/`) });
  const p = q.data;
  if (!p) return null;
  const row = (l: string, v: string, b = false) => <div className={`flex justify-between border-b py-1 ${b ? "font-semibold" : ""}`}><span>{l}</span><span>{ghs(v)}</span></div>;
  return (
    <Panel title={`Profitability (${p.basis})`}>
      <div className="grid gap-x-8 sm:grid-cols-2 text-sm">
        <div>{row("Invoiced revenue (excl. VAT)", p.revenue)}{row("Procurement cost", p.direct_procurement_cost)}
          {row(`Gross profit${p.gross_margin_pct ? ` (${p.gross_margin_pct}%)` : ""}`, p.gross_profit, true)}
          {Object.entries(p.operating_expenses).map(([k, v]) => row(k.replace("_", " "), v))}{row("Financing costs", p.financing_costs.total)}
          {row(`Net profit${p.net_margin_pct ? ` (${p.net_margin_pct}%)` : ""}`, p.net_profit, true)}</div>
        <div>{row("Receivable outstanding", p.balances.outstanding_receivable)}{row("Owed to suppliers", p.balances.outstanding_supplier_payments)}
          {row("VAT collected (owed to tax authority)", p.tax.vat_collected_on_invoices)}{row("Withheld by customer (tax prepaid)", p.tax.withholding_deducted_by_customer)}
          {p.profit_share && <div className="mt-2 text-xs text-slate-600">Proposed share: contractor {ghs(p.profit_share.contractor_amount)}{p.profit_share.departments.map((d) => `, ${d.name} ${ghs(d.amount)}`)}</div>}</div>
      </div>
      <p className="text-xs text-slate-500 mt-2">{p.basis_note} {p.tax.note}</p>
    </Panel>
  );
}
