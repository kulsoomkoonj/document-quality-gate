import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import type { ThresholdProfile } from "../types";

export function ThresholdsPage() {
  const [profiles, setProfiles] = useState<ThresholdProfile[]>([]);
  const [active, setActive] = useState<ThresholdProfile | null>(null);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function load() {
    const data = await api<ThresholdProfile[]>("/api/threshold-profiles");
    setProfiles(data);
    const current = data.find((item) => item.is_active) ?? data[0] ?? null;
    setActive(current);
    setDraft(current ? JSON.stringify(current.thresholds, null, 2) : "");
  }

  useEffect(() => {
    void load().catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load profiles"));
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!active) {
      return;
    }
    setError(null);
    setMessage(null);
    try {
      const thresholds = JSON.parse(draft) as ThresholdProfile["thresholds"];
      await api<ThresholdProfile>(`/api/threshold-profiles/${active.id}`, {
        method: "PUT",
        body: JSON.stringify({ thresholds }),
      });
      setMessage("Saved a new threshold profile version.");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save thresholds");
    }
  }

  return (
    <div className="stack">
      <section className="card">
        <h1>Threshold profiles</h1>
        <p className="muted">Admin-only. Saving creates a new version and writes an audit event. Existing batches keep their snapshot.</p>
        <ul>
          {profiles.map((profile) => (
            <li key={profile.id}>
              {profile.name} v{profile.version} {profile.is_active ? "(active)" : ""}
            </li>
          ))}
        </ul>
      </section>
      {active ? (
        <form className="card" onSubmit={(event) => void onSubmit(event)}>
          <h2>
            Edit {active.name} v{active.version}
          </h2>
          <textarea className="mono" rows={22} value={draft} onChange={(event) => setDraft(event.target.value)} />
          {error ? <p className="error">{error}</p> : null}
          {message ? <p className="ok">{message}</p> : null}
          <button type="submit">Save new version</button>
        </form>
      ) : null}
    </div>
  );
}
