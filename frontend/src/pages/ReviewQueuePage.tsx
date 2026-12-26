import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { DecisionBadge } from "../components/DecisionBadge";
import type { PageSummary } from "../types";

export function ReviewQueuePage() {
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<PageSummary[]>("/api/review-queue")
      .then(setPages)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load queue"));
  }, []);

  return (
    <section className="card">
      <h1>Review queue</h1>
      <p className="muted">Pages whose current decision is review or reject.</p>
      {error ? <p className="error">{error}</p> : null}
      <table>
        <thead>
          <tr>
            <th>File</th>
            <th>Machine</th>
            <th>Final</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {pages.map((page) => (
            <tr key={page.id}>
              <td>
                {page.original_filename} · p{page.page_number}
              </td>
              <td>
                <DecisionBadge value={page.machine_decision} />
              </td>
              <td>
                <DecisionBadge value={page.final_decision} />
              </td>
              <td>
                <Link to={`/pages/${page.id}`}>Review</Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
