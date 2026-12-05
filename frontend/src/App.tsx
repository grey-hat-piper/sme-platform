import { useState } from "react";
import { Route, Routes } from "react-router-dom";
import { getToken } from "./lib/api";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import SupplyContracts from "./pages/SupplyContracts";
import SupplyContractDetail from "./pages/SupplyContractDetail";
import { Items } from "./pages/Directory";
import { Customers, Products, Stores, Suppliers } from "./pages/Master";
import ComingSoon from "./pages/ComingSoon";

export default function App() {
  const [signedIn, setSignedIn] = useState(!!getToken());
  if (!signedIn) return <Login onDone={() => setSignedIn(true)} />;

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<SupplyContracts />} />
        <Route path="contracts" element={<SupplyContracts />} />
        <Route path="contracts/:id" element={<SupplyContractDetail />} />
        <Route path="customers" element={<Customers />} />
        <Route path="products" element={<Products />} />
        <Route path="suppliers" element={<Suppliers />} />
        <Route path="stores" element={<Stores />} />
        <Route path="items" element={<Items />} />
        <Route path="*" element={<ComingSoon />} />
      </Route>
    </Routes>
  );
}
