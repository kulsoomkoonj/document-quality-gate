import { useEffect, useState } from "react";
import { api } from "../api";
import type { AuditEvent } from "../types";

export function AuditPage() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<AuditEvent[]>("/api/audit")
      .then(setEvents)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load audit log"));
  }, []);

  return (
    <section className="card">
      <h1>Audit log</h1>
      {error ? <p className="error">{error}</p> : null}
      <table>
        <thead>
          <tr>
            <th>When</th>
            <th>Actor</th>
            <th>Action</th>
            <th>Resource</th>
            <th>Details</th>
          </tr>
        </thead>
        <tbody>
          {events.map((event) => (
            <tr key={event.id}>
              <td>{new Date(event.created_at).toLocaleString()}</td>
              <td>{event.actor_username ?? "system"}</td>
              <td>{event.action}</td>
              <td>
                {event.resource_type} {event.resource_id}
              </td>
              <td>
                <code className="small">{Object.keys(event.details).length ? JSON.stringify(event.details) : "—"}</code>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
