import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";
import { ApiError } from "../api";
import { useAuth } from "../auth";

const DEMO_ACCOUNTS = [
  { role: "admin", username: "admin", password: "AdminDemo!2026" },
  { role: "reviewer", username: "reviewer", password: "ReviewerDemo!2026" },
  { role: "operator", username: "operator", password: "OperatorDemo!2026" },
];

export function LoginPage() {
  const { user, login } = useAuth();
  const [username, setUsername] = useState("operator");
  const [password, setPassword] = useState("OperatorDemo!2026");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  if (user) {
    return <Navigate to="/" replace />;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError(null);
    try {
      await login(username, password);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="card login-card" onSubmit={(event) => void onSubmit(event)}>
        <h1>Document Quality Gate</h1>
        <p className="muted">Sign in to upload scans, watch batch progress, and review quality decisions.</p>
        <label>
          Username
          <input value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
          />
        </label>
        {error ? <p className="error">{error}</p> : null}
        <button type="submit" disabled={pending}>
          {pending ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <aside className="card demo-card">
        <h2>Local demo accounts</h2>
        <p className="muted">These credentials exist only when demo seeding is enabled.</p>
        <table>
          <thead>
            <tr>
              <th>Role</th>
              <th>Username</th>
              <th>Password</th>
            </tr>
          </thead>
          <tbody>
            {DEMO_ACCOUNTS.map((account) => (
              <tr key={account.username}>
                <td>{account.role}</td>
                <td>
                  <button
                    type="button"
                    className="linkish"
                    onClick={() => {
                      setUsername(account.username);
                      setPassword(account.password);
                    }}
                  >
                    {account.username}
                  </button>
                </td>
                <td>
                  <code>{account.password}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </aside>
    </div>
  );
}
