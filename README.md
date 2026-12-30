# URL Content Extractor
FastAPI + PostgreSQL + static frontend. Submit a URL -> fetch safely -> store title, canonical URL, readable text.

Run: `docker compose up --build` -> http://localhost:8000
Or: `pip install -r requirements.txt; DATABASE_URL=postgresql://... uvicorn app.main:app`
Tests: `pytest tests`

API: POST /api/extract {"url"}, GET /api/extractions, GET /api/extractions/{id}, GET /healthz

Safety: http(s) only, no embedded credentials, private/loopback/link-local IPs blocked (re-checked on every redirect),
10s timeout, 5 redirects max, 2 MB cap, HTML/text content types only.
Known limits: no JS rendering (JS-only pages are stored as `empty`); DNS-rebinding TOCTOU not fully closed; no auth/rate limiting.

Deploy: push to GitLab, then host the Docker image with a managed Postgres (render.yaml is a Blueprint example); set DATABASE_URL.
