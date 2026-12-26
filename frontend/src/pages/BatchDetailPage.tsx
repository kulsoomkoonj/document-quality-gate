import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";
import { DecisionBadge } from "../components/DecisionBadge";
import type { BatchDetail, BatchProgressEvent, PageSummary } from "../types";

export function BatchDetailPage() {
  const { batchId } = useParams();
  const [batch, setBatch] = useState<BatchDetail | null>(null);
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [status, setStatus] = useState("queued");
  const [processed, setProcessed] = useState(0);
  const [pageCount, setPageCount] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!batchId) {
      return;
    }
    let cancelled = false;
    api<BatchDetail>(`/api/batches/${batchId}`)
      .then((detail) => {
        if (cancelled) {
          return;
        }
        setBatch(detail);
        setPages(detail.pages);
        setStatus(detail.status);
        setProcessed(detail.processed_count);
        setPageCount(detail.page_count);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load batch"));

    const source = new EventSource(`/api/batches/${batchId}/events`, { withCredentials: true });
    source.addEventListener("progress", (event) => {
      const payload = JSON.parse((event as MessageEvent).data) as BatchProgressEvent;
      setStatus(payload.status);
      setProcessed(payload.processed_count);
      setPageCount(payload.page_count);
      setPages(payload.pages);
    });
    source.addEventListener("done", (event) => {
      const payload = JSON.parse((event as MessageEvent).data) as BatchProgressEvent;
      setStatus(payload.status);
      setProcessed(payload.processed_count);
      setPageCount(payload.page_count);
      setPages(payload.pages);
      source.close();
    });
    source.onerror = () => {
      source.close();
    };
    return () => {
      cancelled = true;
      source.close();
    };
  }, [batchId]);

  if (error) {
    return <p className="error">{error}</p>;
  }
  if (!batch) {
    return <p>Loading batch…</p>;
  }

  const percent = pageCount === 0 ? 0 : Math.round((processed / pageCount) * 100);

  return (
    <div className="stack">
      <section className="card">
        <h1>{batch.name}</h1>
        <p>
          Status: <strong>{status}</strong> · {processed}/{pageCount} pages
        </p>
        <div className="progress" aria-label="Batch progress">
          <div style={{ width: `${percent}%` }} />
        </div>
        <p className="muted">Live updates use Server-Sent Events from the job worker.</p>
      </section>
      <section className="card">
        <h2>Pages</h2>
        <table>
          <thead>
            <tr>
              <th>File</th>
              <th>Page</th>
              <th>Machine</th>
              <th>Final</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {pages.map((page) => (
              <tr key={page.id}>
                <td>{page.original_filename}</td>
                <td>{page.page_number}</td>
                <td>
                  <DecisionBadge value={page.machine_decision} />
                </td>
                <td>
                  <DecisionBadge value={page.final_decision} />
                </td>
                <td>
                  <Link to={`/pages/${page.id}`}>Open</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
