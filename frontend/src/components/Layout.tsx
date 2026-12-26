import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth";

export function Layout() {
  const { user, logout } = useAuth();
  if (!user) {
    return <Outlet />;
  }
  const canReview = user.role === "reviewer" || user.role === "admin";
  const isAdmin = user.role === "admin";
  return (
    <div className="shell">
      <header className="topbar">
        <div>
          <strong>Document Quality Gate</strong>
          <span className="muted"> local-first scan review</span>
        </div>
        <nav>
          <NavLink to="/">Batches</NavLink>
          {canReview ? <NavLink to="/review">Review queue</NavLink> : null}
          {canReview ? <NavLink to="/audit">Audit log</NavLink> : null}
          {isAdmin ? <NavLink to="/thresholds">Thresholds</NavLink> : null}
        </nav>
        <div className="session">
          <span>
            {user.username} · {user.role}
          </span>
          <button type="button" onClick={() => void logout()}>
            Sign out
          </button>
        </div>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
