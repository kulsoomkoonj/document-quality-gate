import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { AuditPage } from "./pages/AuditPage";
import { BatchDetailPage } from "./pages/BatchDetailPage";
import { BatchesPage } from "./pages/BatchesPage";
import { LoginPage } from "./pages/LoginPage";
import { PageReviewPage } from "./pages/PageReviewPage";
import { ReviewQueuePage } from "./pages/ReviewQueuePage";
import { ThresholdsPage } from "./pages/ThresholdsPage";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return <p className="content">Loading session…</p>;
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

function RequireRole({ roles, children }: { roles: Array<"admin" | "reviewer" | "operator">; children: ReactNode }) {
  const { user } = useAuth();
  if (!user || !roles.includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  return children;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route path="/" element={<BatchesPage />} />
        <Route path="/batches/:batchId" element={<BatchDetailPage />} />
        <Route path="/pages/:pageId" element={<PageReviewPage />} />
        <Route
          path="/review"
          element={
            <RequireRole roles={["reviewer", "admin"]}>
              <ReviewQueuePage />
            </RequireRole>
          }
        />
        <Route
          path="/audit"
          element={
            <RequireRole roles={["reviewer", "admin"]}>
              <AuditPage />
            </RequireRole>
          }
        />
        <Route
          path="/thresholds"
          element={
            <RequireRole roles={["admin"]}>
              <ThresholdsPage />
            </RequireRole>
          }
        />
      </Route>
    </Routes>
  );
}
