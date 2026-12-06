import { useState } from "react";
import { Route, Routes } from "react-router-dom";
import { getToken } from "./lib/api";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import SupplyContracts from "./pages/SupplyContracts";
import SupplyContractDetail from "./pages/SupplyContractDetail";
import { Items } from "./pages/Directory";
import { Customers, Products, Suppliers } from "./pages/Master";
import MarketPrices from "./pages/MarketPrices";
import Accounts from "./pages/Accounts";
import ComingSoon from "./pages/ComingSoon";

export default function App() {
  const [signedIn, setSignedIn] = useState(!!getToken());
  if (!signedIn) return <Login onDone={() => setSignedIn(true)} />;

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="accounts" element={<Accounts />} />
        <Route path="contracts" element={<SupplyContracts />} />
        <Route path="contracts/:id" element={<SupplyContractDetail />} />
        <Route path="customers" element={<Customers />} />
        <Route path="products" element={<Products />} />
        <Route path="suppliers" element={<Suppliers />} />
        <Route path="market-prices" element={<MarketPrices />} />
        <Route path="items" element={<Items />} />
        <Route path="*" element={<ComingSoon />} />
      </Route>
    </Routes>
  );
}
