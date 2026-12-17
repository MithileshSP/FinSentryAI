
import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  ArrowLeftRight,
  ClipboardCheck,
  ChartNoAxesCombined,
  Wallet,
  ShieldAlert,
  Settings,
  ShieldCheck,
} from "lucide-react";

const navigation = [
  { name: "Dashboard", path: "/", icon: LayoutDashboard },
  { name: "Transactions", path: "/transactions", icon: ArrowLeftRight },
  { name: "Review Inbox", path: "/review", icon: ClipboardCheck },
  { name: "Analytics", path: "/analytics", icon: ChartNoAxesCombined },
  { name: "Budgets", path: "/budgets", icon: Wallet },
  { name: "Risk Alerts", path: "/risk-alerts", icon: ShieldAlert },
  { name: "Settings", path: "/settings", icon: Settings },
];

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-icon">
          <ShieldCheck size={23} />
        </div>
        <div>
          <h2>FinSentry</h2>
          <span>Financial Intelligence</span>
        </div>
      </div>

      <p className="nav-label">WORKSPACE</p>

      <nav className="navigation">
        {navigation.map(({ name, path, icon: Icon }) => (
          <NavLink
            key={path}
            to={path}
            end={path === "/"}
            className={({ isActive }) =>
              `nav-link ${isActive ? "active" : ""}`
            }
          >
            <Icon size={19} />
            <span>{name}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="status-dot" />
        <span>Financial protection active</span>
      </div>
    </aside>
  );
}
