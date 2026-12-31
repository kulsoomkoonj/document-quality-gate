# Document Quality Gate

[![CI](https://github.com/kulsoomkoonj/document-quality-gate/actions/workflows/ci.yml/badge.svg)](https://github.com/kulsoomkoonj/document-quality-gate/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-1F2937?style=flat-square)

Catch unreadable scans before they enter an intake queue. Document Quality Gate scores each page for blur, skew, exposure, blank content, and in-batch duplicates, then sends review and reject pages to a human queue with an audit record.

The product runs locally. It does not call paid vision APIs, and it does not perform OCR or extract fields from documents.

## Why teams use it

Intake staff often discover a blurred, skewed, or blank scan only after a reviewer opens the file. Document Quality Gate checks the image first, keeps a machine decision on every page, and lets a reviewer override that decision with a required comment. Operators can upload a batch, watch progress, and see which pages need a rescan.

## Features

Verified in the local Docker stack and automated tests:

- Batch upload of PNG, JPEG, TIFF, and PDF files
- Page-level quality checks for blur, skew, exposure, blank pages, resolution, crop risk, and in-batch duplicates
- Pass, review, and reject decisions with metric scores and reasons
- Human review queue for pages whose current decision is review or reject
- Reviewer overrides that keep the original machine decision and write an audit event
- Role-based access for operator, reviewer, and admin
- Live batch progress in the browser
- Local demo accounts and a synthetic sample batch when demo seeding is opted in

## Screenshots

Captured from the local Docker stack after the synthetic sample batch finished processing.

![Batches dashboard with the completed synthetic sample batch](docs/screenshots/dashboard.png)

![Review queue showing rejected synthetic pages and one reviewer override](docs/screenshots/review_queue.png)

## Quick start

Requirements: Docker Compose.

```bash
docker compose up --build
```

Open [http://localhost:8080](http://localhost:8080).

Demo accounts stay off unless seeding is opted in. The Compose file enables the local demo with `SEED_DEMO=true`. Use these credentials only on that local stack:

| Role | Username | Password |
| --- | --- | --- |
| admin | `admin` | `AdminDemo!2026` |
| reviewer | `reviewer` | `ReviewerDemo!2026` |
| operator | `operator` | `OperatorDemo!2026` |

On first start with demo seeding enabled, the API loads a synthetic sample batch of sharp, blurred, skewed, dark, blank, cropped, and duplicate pages. Sign in as `reviewer` to open the review queue.

Do not enable demo accounts in a shared or production deployment. Keep `SEED_DEMO=false`, set `ENVIRONMENT=production`, and replace `JWT_SECRET`. Production startup refuses `SEED_DEMO=true` and disables leftover `admin`, `reviewer`, and `operator` demo accounts.

## Review workflow

1. An operator signs in and uploads a named batch.
2. The worker rasterizes each page and scores blur, skew, exposure, blank content, resolution, crop risk, and duplicates against the active threshold profile.
3. Each page receives a machine decision of pass, review, or reject. The worst metric decides the page.
4. Reviewers and admins open the review queue, inspect the page image and scores, and override the decision with a comment.
5. The override is stored with the previous decision, the new decision, the reviewer, and an audit event. Operators can inspect scores but cannot override them.

## Configuration

Copy `.env.example` for non-Docker runs. Important settings:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL 16 connection string |
| `JWT_SECRET` | Session signing secret, at least 32 characters |
| `ENVIRONMENT` | Use `development` locally and `production` for any shared deployment |
| `SEED_DEMO` | Demo account opt-in. Default is off. Enable only for a local non-production demo |
| `DEMO_ADMIN_PASSWORD`, `DEMO_REVIEWER_PASSWORD`, `DEMO_OPERATOR_PASSWORD` | Required only when `SEED_DEMO=true` |
| `COOKIE_SECURE` | Set `true` behind HTTPS |
| `STORAGE_DIR` | Directory for uploaded originals and page images, outside any web root |
| `LOGIN_RATE_LIMIT`, `UPLOAD_RATE_LIMIT` | Request limits for login and upload |

Admins can version the quality thresholds in the UI. Default thresholds are tuned for the included synthetic pages and typical office scans.

## What this product does not do

Document Quality Gate measures image quality. It does not read text, classify document types, or extract fields. Duplicate detection compares pages inside one batch. Unusual layouts, stamps, or colored paper can produce false review or reject results.

## Roadmap

Not available yet: OCR, data extraction, and a hosted multi-tenant service.

## License

MIT © 2026 Kulsoom Koonj. See [LICENSE](LICENSE).
