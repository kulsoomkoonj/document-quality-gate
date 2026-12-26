import { useEffect, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { api, ApiError, imageUrl } from "../api";
import { useAuth } from "../auth";
import { DecisionBadge } from "../components/DecisionBadge";
import type { Decision, PageDetail } from "../types";

export function PageReviewPage() {
  const { pageId } = useParams();
  const { user } = useAuth();
  const [page, setPage] = useState<PageDetail | null>(null);
  const [decision, setDecision] = useState<Decision>("review");
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const canReview = user?.role === "reviewer" || user?.role === "admin";

  useEffect(() => {
    if (!pageId) {
      return;
    }
    api<PageDetail>(`/api/pages/${pageId}`)
      .then((detail) => {
        setPage(detail);
        if (detail.final_decision) {
          setDecision(detail.final_decision);
        }
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load page"));
  }, [pageId]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!pageId) {
      return;
    }
    setPending(true);
    setError(null);
    try {
      const updated = await api<PageDetail>(`/api/pages/${pageId}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, comment }),
      });
      setPage(updated);
      setComment("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Review failed");
    } finally {
      setPending(false);
    }
  }

  if (!page) {
    return error ? <p className="error">{error}</p> : <p>Loading page…</p>;
  }

  return (
    <div className="review-grid">
      <section className="card">
        <h1>
          {page.original_filename} · page {page.page_number}
        </h1>
        <p>
          Machine <DecisionBadge value={page.machine_decision} /> · Final <DecisionBadge value={page.final_decision} />
        </p>
        <img className="page-image" src={imageUrl(page.id)} alt={`Scan of page ${page.page_number}`} />
      </section>
      <section className="stack">
        <div className="card">
          <h2>Metric scores</h2>
          <table className="metric-table">
            <thead>
              <tr>
                <th>Metric</th>
                <th>Score</th>
                <th>Outcome</th>
                <th>Reason</th>
              </tr>
            </thead>
            <tbody>
              {page.quality_results.map((result) => (
                <tr key={result.metric}>
                  <td>{result.metric}</td>
                  <td>{result.score}</td>
                  <td>
                    <DecisionBadge value={result.outcome} />
                  </td>
                  <td>
                    {result.reason}
                    <div className="muted small">
                      Thresholds:{" "}
                      {Object.entries(result.threshold)
                        .map(([key, value]) => `${key}=${value}`)
                        .join(", ")}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {canReview ? (
          <form className="card" onSubmit={(event) => void onSubmit(event)}>
            <h2>Reviewer override</h2>
            <p className="muted">The machine decision is preserved. Overrides are stored separately and audited.</p>
            <label>
              Decision
              <select value={decision} onChange={(event) => setDecision(event.target.value as Decision)}>
                <option value="pass">pass</option>
                <option value="review">review</option>
                <option value="reject">reject</option>
              </select>
            </label>
            <label>
              Comment
              <textarea value={comment} onChange={(event) => setComment(event.target.value)} rows={4} required minLength={3} />
            </label>
            {error ? <p className="error">{error}</p> : null}
            <button type="submit" disabled={pending}>
              {pending ? "Saving…" : "Save override"}
            </button>
          </form>
        ) : (
          <div className="card">
            <h2>Reviewer override</h2>
            <p className="muted">Operators can inspect scores. Only reviewers and admins can override a decision.</p>
          </div>
        )}
        {page.reviews.length > 0 ? (
          <div className="card">
            <h2>Override history</h2>
            <ul>
              {page.reviews.map((review) => (
                <li key={review.id}>
                  {review.previous_decision ?? "none"} → {review.new_decision}: {review.comment}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </section>
    </div>
  );
}
