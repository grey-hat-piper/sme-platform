import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { Route, Routes } from "react-router-dom";
import { supabase } from "./lib/supabase";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import CashBook from "./pages/CashBook";
import Customers from "./pages/Customers";
import Contracts from "./pages/Contracts";
import ContractDetail from "./pages/ContractDetail";
import ComingSoon from "./pages/ComingSoon";

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => { setSession(data.session); setReady(true); });
    const { data: sub } = supabase.auth.onAuthStateChange((_e, s) => setSession(s));
    return () => sub.subscription.unsubscribe();
  }, []);

  if (!ready) return null;
  if (!session) return <Login />;

  return (
    <Routes>
      <Route element={<Layout email={session.user.email ?? ""} />}>
        <Route index element={<Dashboard />} />
        <Route path="cash-book" element={<CashBook />} />
        <Route path="customers" element={<Customers />} />
        <Route path="contracts" element={<Contracts />} />
        <Route path="contracts/:id" element={<ContractDetail />} />
        <Route path="*" element={<ComingSoon />} />
      </Route>
    </Routes>
  );
}
