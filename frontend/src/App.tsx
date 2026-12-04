import { useState } from "react";
import { Route, Routes } from "react-router-dom";
import { getToken } from "./lib/api";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import CashBook from "./pages/CashBook";
import Customers from "./pages/Customers";
import Contracts from "./pages/Contracts";
import ContractDetail from "./pages/ContractDetail";
import PriceComparison from "./pages/PriceComparison";
import Procurement from "./pages/Procurement";
import ProcurementDetail from "./pages/ProcurementDetail";
import Deliveries from "./pages/Deliveries";
import Invoices from "./pages/Invoices";
import CustomerPayments from "./pages/CustomerPayments";
import Expenses from "./pages/Expenses";
import Settings from "./pages/Settings";
import PriceSheets from "./pages/PriceSheets";
import PriceSheetEditor from "./pages/PriceSheetEditor";
import { Items } from "./pages/Directory";
import { Products, Stores, Suppliers as SupplierDir } from "./pages/Master";
import ComingSoon from "./pages/ComingSoon";

export default function App() {
  const [signedIn, setSignedIn] = useState(!!getToken());
  if (!signedIn) return <Login onDone={() => setSignedIn(true)} />;

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<PriceSheets />} />
        <Route path="sheets/:id" element={<PriceSheetEditor />} />
        <Route path="cash-book" element={<CashBook />} />
        <Route path="customers" element={<Customers />} />
        <Route path="contracts" element={<Contracts />} />
        <Route path="contracts/:id" element={<ContractDetail />} />
        <Route path="suppliers" element={<SupplierDir />} />
        <Route path="items" element={<Items />} />
        <Route path="products" element={<Products />} />
        <Route path="stores" element={<Stores />} />
        <Route path="price-comparison" element={<PriceComparison />} />
        <Route path="procurement" element={<Procurement />} />
        <Route path="procurement/:id" element={<ProcurementDetail />} />
        <Route path="deliveries" element={<Deliveries />} />
        <Route path="invoices" element={<Invoices />} />
        <Route path="customer-payments" element={<CustomerPayments />} />
        <Route path="expenses" element={<Expenses />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<ComingSoon />} />
      </Route>
    </Routes>
  );
}
