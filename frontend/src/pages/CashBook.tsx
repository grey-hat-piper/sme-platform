import { useQuery } from "@tanstack/react-query";
import { api, ghs } from "../lib/api";

type Txn = {
  id: number; reference: string; date: string; account_name: string; direction: "in" | "out";
  amount: string; category_code: string; description: string; status: string;
};

export default function CashBook() {
  const { data, error, isLoading } = useQuery({
    queryKey: ["transactions"], queryFn: () => api<{ results: Txn[] }>("/transactions/"),
  });
  if (isLoading) return <p>Loading…</p>;
  if (error || !data) return <p className="text-red-600">{String(error)}</p>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-navy-900">Cash Book</h1>
      {data.results.length === 0 ? (
        <p className="text-slate-500">No transactions yet. Add accounts and opening balances to begin.</p>
      ) : (
        <div className="bg-white rounded-lg border overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500"><tr>
              <th className="p-2">Date</th><th>Ref</th><th>Account</th><th>Category</th><th>Description</th>
              <th className="text-right">In</th><th className="text-right pr-2">Out</th></tr></thead>
            <tbody>
              {data.results.map((t) => (
                <tr key={t.id} className={`border-t ${t.status === "reversed" ? "line-through text-slate-400" : ""}`}>
                  <td className="p-2">{t.date}</td><td>{t.reference}</td><td>{t.account_name}</td>
                  <td>{t.category_code}</td><td>{t.description}</td>
                  <td className="text-right text-accent">{t.direction === "in" ? ghs(t.amount) : ""}</td>
                  <td className="text-right pr-2">{t.direction === "out" ? ghs(t.amount) : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
