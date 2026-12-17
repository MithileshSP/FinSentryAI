
import { BrowserRouter, Routes, Route } from "react-router-dom";

import Layout from "./components/common/Layout";

import Dashboard from "./pages/Dashboard";
import Transactions from "./pages/Transactions";
import Review from "./pages/Review";
import Analytics from "./pages/Analytics";
import Budgets from "./pages/Budgets";
import RiskAlerts from "./pages/RiskAlerts";
import Settings from "./pages/Settings";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/transactions" element={<Transactions />} />
          <Route path="/review" element={<Review />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/budgets" element={<Budgets />} />
          <Route path="/risk-alerts" element={<RiskAlerts />} />
          <Route path="/settings" element={<Settings />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
