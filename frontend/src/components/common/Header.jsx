
import { Bell, UserCircle } from "lucide-react";

export default function Header() {
  return (
    <header className="header">
      <div>
        <span className="header-label">FINANCIAL OVERVIEW</span>
        <h3>Welcome to FinSentry</h3>
      </div>

      <div className="header-actions">
        <button className="icon-button" aria-label="Notifications">
          <Bell size={20} />
        </button>

        <div className="profile">
          <UserCircle size={30} />
          <span>My Account</span>
        </div>
      </div>
    </header>
  );
}
