# Document Quality Gate

[![CI](https://github.com/kulsoomkoonj/document-quality-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/kulsoomkoonj/document-quality-gate/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-1F2937?style=flat-square)

Local-first scanned-document quality review for intake batches. Operators upload PNG, JPEG, TIFF, or PDF files. A PostgreSQL-backed worker runs deterministic OpenCV checks, streams progress over Server-Sent Events, and reviewers override machine decisions with an audited comment.

This repository is a private draft for portfolio review. It is not a hosted service and it does not call paid vision APIs.

## Architecture

```mermaid
flowchart LR
  Browser["Browser React UI"] --> FastAPI["FastAPI REST + SSE"]
  FastAPI --> Jobs["PostgreSQL jobs"]
  Jobs --> Worker["SKIP LOCKED worker"]
  Worker --> OpenCV["OpenCV quality engine"]
  OpenCV --> FastAPI
  FastAPI --> SSE["SSE batch progress"]
  SSE --> Browser
```

1. The browser talks to FastAPI with HttpOnly cookie sessions.
2. Uploads are validated, stored under generated UUIDs, and enqueued as `jobs` rows.
3. The worker claims work with `SELECT ... FOR UPDATE SKIP LOCKED`.
4. Each page is rasterized and scored by the local vision engine.
5. The batch SSE endpoint streams processed counts and page decisions until the job finishes.

## Features

- Role-based access for `admin`, `reviewer`, and `operator`, enforced on the server.
- Batch upload, live progress, page review, audit log, and versioned threshold profiles.
- Quality checks: blur, skew, exposure, blank page, resolution, crop risk, and in-batch duplicates.
- Synthetic fixture generator and optional local demo accounts. No real candidate or personal data.
- Transactional worker with bounded retries. Redis and Celery are not required.

## Security design

- Passwords hashed with Argon2.
- Short-lived JWT access tokens and rotating refresh tokens in `HttpOnly` cookies.
- Refresh-token reuse detection revokes the remaining session family.
- Mutating requests require the `X-Requested-With: document-quality-gate` header.
- Upload defenses: size cap, page-count cap, magic-byte sniffing, Pillow pixel limit, UUID storage outside the web root.
- Login and upload endpoints are rate-limited.
- Secrets come from environment variables. See `.env.example`.
- Demo accounts are off by default. They are created only when `SEED_DEMO=true` in a non-production environment. Production startup refuses that flag and disables leftover `admin`, `reviewer`, and `operator` demo accounts.

Cookie flags default to local HTTP (`Secure=false`, `SameSite=Lax`). Set `COOKIE_SECURE=true` behind HTTPS.

## Local setup

Requirements: Docker Compose.

```bash
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080).

The Compose file opts in to the local demo with `ENVIRONMENT=development` and `SEED_DEMO=true`. Those published credentials exist only for this local stack:

| Role | Username | Password |
| --- | --- | --- |
| admin | `admin` | `AdminDemo!2026` |
| reviewer | `reviewer` | `ReviewerDemo!2026` |
| operator | `operator` | `OperatorDemo!2026` |

The API seeds a synthetic sample batch on first start when demo seeding is opted in. Demo accounts stay off unless that flag is set. Do not enable `SEED_DEMO` in any shared or production deployment, and set `ENVIRONMENT=production` there. Production startup refuses `SEED_DEMO=true` and disables leftover demo accounts if they already exist. Change `JWT_SECRET` before any shared deployment.

### Non-Docker development

1. Start PostgreSQL 16 and create database `document_quality_gate`.
2. Copy `.env.example` to `.env` and export the variables. Leave `SEED_DEMO=false` unless you are running a local demo, in which case set `SEED_DEMO=true` and the `DEMO_*_PASSWORD` values from the table above.
3. Backend:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

4. In another terminal: `python -m app.worker`
5. Frontend: `cd frontend && npm install && npm run dev`

## API summary

| Method | Path | Access |
| --- | --- | --- |
| POST | `/api/auth/login` | public |
| POST | `/api/auth/refresh` | refresh cookie |
| POST | `/api/auth/logout` | session |
| GET | `/api/auth/me` | session |
| POST | `/api/batches` | operator+ |
| GET | `/api/batches` | operator+ |
| GET | `/api/batches/{id}` | operator+ |
| GET | `/api/batches/{id}/events` | operator+, SSE |
| GET | `/api/pages/{id}` | operator+ |
| GET | `/api/pages/{id}/image` | operator+ |
| POST | `/api/pages/{id}/review` | reviewer, admin |
| GET | `/api/review-queue` | reviewer, admin |
| GET | `/api/threshold-profiles` | operator+ |
| PUT | `/api/threshold-profiles/{id}` | admin |
| GET | `/api/audit` | reviewer, admin |
| GET | `/api/health` | public |

## Tests

```bash
cd backend && pytest -q
cd frontend && npm test && npm run build
```

Backend tests run against PostgreSQL 16. They cover vision fixtures, threshold decisions, upload rejection, auth rotation, RBAC denials, `SKIP LOCKED` claiming, job retry, SSE payloads, and Alembic upgrade from an empty database.

## Limitations

The vision engine uses deterministic image-quality heuristics. It does **not** measure OCR accuracy, handwriting quality, or semantic completeness. Thresholds are tuned for the included synthetic pages and typical office scans; unusual layouts, stamps, or colored paper can produce false review or reject outcomes. Duplicate detection uses perceptual dHash distance within a single batch, not a global archive. PDF pages are rasterized locally with PDFium; encrypted or malformed PDFs are rejected.

## Screenshots

Captured from the local Docker stack with seeded synthetic pages.

![Login with demo accounts](docs/screenshots/login.png)

![Batch upload and list](docs/screenshots/batch_upload_list.png)

![Live batch progress](docs/screenshots/batch_progress.png)

![Page review with metric scores](docs/screenshots/page_review.png)

![Reviewer override form](docs/screenshots/page_review_override.png)

![Audit log](docs/screenshots/audit_log.png)

![Admin threshold editor](docs/screenshots/threshold_editor.png)

## AI-Assisted Development Disclosure

This project was designed and implemented with AI-assisted development tools. The application code, tests, Docker setup, and documentation were generated and iterated with an AI coding agent, then executed locally against PostgreSQL 16, pytest, Vitest, and Docker image builds. A human owner should still review security settings, threshold values, and publication readiness before any public release.

## License

MIT © 2026 Kulsoom Koonj. See [LICENSE](LICENSE).
