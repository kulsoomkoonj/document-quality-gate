import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api";
import type { Batch } from "../types";

export function BatchesPage() {
  const navigate = useNavigate();
  const [batches, setBatches] = useState<Batch[]>([]);
  const [name, setName] = useState("New scan batch");
  const [files, setFiles] = useState<FileList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function refresh() {
    const data = await api<Batch[]>("/api/batches");
    setBatches(data);
  }

  useEffect(() => {
    void refresh().catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load batches"));
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!files || files.length === 0) {
      setError("Choose at least one PNG, JPEG, TIFF, or PDF file.");
      return;
    }
    setPending(true);
    setError(null);
    const body = new FormData();
    body.append("name", name);
    Array.from(files).forEach((file) => body.append("files", file));
    try {
      const created = await api<Batch>("/api/batches", { method: "POST", body });
      navigate(`/batches/${created.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="stack">
      <section className="card">
        <h1>Batch upload</h1>
        <p className="muted">PNG, JPEG, TIFF, and PDF are accepted. Files are stored by generated identifier, not original name.</p>
        <form className="upload-form" onSubmit={(event) => void onSubmit(event)}>
          <label>
            Batch name
            <input value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <label>
            Files
            <input
              type="file"
              multiple
              accept=".png,.jpg,.jpeg,.tif,.tiff,.pdf,image/png,image/jpeg,image/tiff,application/pdf"
              onChange={(event) => setFiles(event.target.files)}
            />
          </label>
          <button type="submit" disabled={pending}>
            {pending ? "Uploading…" : "Upload batch"}
          </button>
        </form>
        {error ? <p className="error">{error}</p> : null}
      </section>
      <section className="card">
        <h2>Batches</h2>
        {batches.length === 0 ? <p className="muted">No batches yet.</p> : null}
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Status</th>
              <th>Progress</th>
              <th>Created</th>
            </tr>
          </thead>
          <tbody>
            {batches.map((batch) => (
              <tr key={batch.id}>
                <td>
                  <Link to={`/batches/${batch.id}`}>{batch.name}</Link>
                </td>
                <td>{batch.status}</td>
                <td>
                  {batch.processed_count}/{batch.page_count}
                </td>
                <td>{new Date(batch.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
