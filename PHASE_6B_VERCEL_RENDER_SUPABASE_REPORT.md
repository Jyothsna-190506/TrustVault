# TrustVault — Phase 6B Production Architecture Report (Vercel + Render + Supabase)

**Project Path:** `C:\TrustVault`  
**Approved Architecture:** Vercel (React/Vite Frontend + `/api` Same-Origin Proxy) → Render (Python 3.13 + Django + Gunicorn Backend) → Supabase (PostgreSQL via Session Pooler + Private Storage Bucket `trustvault-documents`)  
**Status:** Configuration adapted and verified locally; **not committed, pushed, migrated against Supabase, or deployed yet**.  
*(Previous Phase 6A all-in-one report preserved at [PHASE_6A_PRODUCTION_READINESS_REPORT.md](file:///c:/TrustVault/PHASE_6A_PRODUCTION_READINESS_REPORT.md).)*

---

## 1. Architecture

```text
Browser (https://<vercel-app>.vercel.app)
  │  Same-origin HTTPS requests + Host-only cookies (sessionid, csrftoken)
  ▼
Vercel Edge Network (React/Vite SPA from frontend/dist)
  ├── Static / SPA routes (/ , /dashboard , /vault , /shared-with-me , /assets/*)
  │     └── Served directly from Vercel CDN (SPA fallback to /index.html)
  └── /api/:path* (External Rewrite Proxy, Cache-Control: no-store)
        │  Forwards Cookie, X-CSRFToken, Origin, Referer -> https://<render-backend>.onrender.com/api/:path*
        ▼
Render Docker Web Service (Python 3.13 + Gunicorn + Django + WhiteNoise)
  ├── /static/*           -> Django Admin static assets via WhiteNoise
  ├── /admin/*            -> Django Admin
  ├── /api/health/        -> PostgreSQL SELECT 1 readiness check
  └── /api/*              -> DRF API (SessionAuthentication + CSRF + ApiNoCacheMiddleware)
        ├──▶ Supabase PostgreSQL (Supavisor Session Pooler IPv4 port 5432, SSL required)
        └──▶ Supabase Private Storage (bucket: trustvault-documents via service_role key)
```

---

## 2. Changed & Created Files

| File | Action | Purpose |
|---|---|---|
| [vercel.json](file:///c:/TrustVault/vercel.json) | Created | Root-level Vercel configuration (`framework: vite`, `frontend` build commands, `/api/:path*` external rewrite placeholder, `no-store` API headers, React Router SPA fallback) |
| [frontend/vercel.json](file:///c:/TrustVault/frontend/vercel.json) | Created | Mirrors Vercel routing/rewrite/no-cache rules inside `frontend/` so Vercel applies them when Project Root Directory is set to `frontend` |
| [frontend/.env.example](file:///c:/TrustVault/frontend/.env.example) | Modified | Clarifies that `VITE_API_BASE_URL` remains unset in both local dev and Vercel production so Axios uses relative `/api` |
| [Dockerfile](file:///c:/TrustVault/Dockerfile) | Modified | Adapted to backend-only Python 3.13 + Gunicorn + WhiteNoise image (removes Node/React build stage, collects Django Admin static files, drops root to `appuser`) |
| [.dockerignore](file:///c:/TrustVault/.dockerignore) | Modified | Excludes `frontend/`, `vercel.json`, `.env`, `venv`, `staticfiles`, and markdown docs from the backend Docker context |
| [render.yaml](file:///c:/TrustVault/render.yaml) | Modified | Removed Render Free PostgreSQL provisioning; configures backend-only `trustvault-api` service (`runtime: docker`, `region: oregon`, `/api/health/`) with `DATABASE_URL` and `CSRF_TRUSTED_ORIGINS` as secrets/dashboard-provided env vars and `CORS_ALLOWED_ORIGINS=""` |
| [backend/apps/accounts/middleware.py](file:///c:/TrustVault/backend/apps/accounts/middleware.py) | Created | `ApiNoCacheMiddleware` enforcing `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache` on all `/api/` responses |
| [backend/config/settings.py](file:///c:/TrustVault/backend/config/settings.py) | Modified | Registered `ApiNoCacheMiddleware`, added `DB_CONN_MAX_AGE` (default `60`), explicit host-only `SESSION_COOKIE_DOMAIN = None` / `CSRF_COOKIE_DOMAIN = None`, stripped trailing `/` on origin lists, and disabled `CORS_ALLOWED_ORIGINS` by default when `DEBUG=False` |
| [backend/.env.example](file:///c:/TrustVault/backend/.env.example) | Modified | Documented Supabase Session Pooler `DATABASE_URL`, `DB_CONN_MAX_AGE`, and Vercel `CSRF_TRUSTED_ORIGINS` with empty `CORS_ALLOWED_ORIGINS` |
| [backend/apps/accounts/tests_production.py](file:///c:/TrustVault/backend/apps/accounts/tests_production.py) | Modified | Updated production settings test (`CORS_ALLOWED_ORIGINS == []`, `SESSION_COOKIE_DOMAIN is None`, `CSRF_COOKIE_DOMAIN is None`) and added `test_vercel_proxy_session_csrf_and_no_cache_flow` |
| [PHASE_6B_VERCEL_RENDER_SUPABASE_REPORT.md](file:///c:/TrustVault/PHASE_6B_VERCEL_RENDER_SUPABASE_REPORT.md) | Created | This Phase 6B architecture, security, and verification report |

---

## 3. Vercel Configuration

- **Project Build Settings:**
  - **Root Directory:** `frontend`
  - **Framework Preset:** `Vite`
  - **Build Command:** `npm run build`
  - **Output Directory:** `dist`
  - **API Base URL:** `/api` (`VITE_API_BASE_URL` intentionally unset in [client.js](file:///c:/TrustVault/frontend/src/api/client.js))
- **Root Directory Subtlety Resolved:** Vercel scopes `vercel.json` lookup to the configured Vercel Project Root Directory. Both root-level [vercel.json](file:///c:/TrustVault/vercel.json) and [frontend/vercel.json](file:///c:/TrustVault/frontend/vercel.json) are provided so `/api/:path*` rewrites, SPA fallback, and `no-store` headers apply whether Vercel Root Directory is `frontend` or `.`. Before deploying, replace `REPLACE_WITH_RENDER_BACKEND_DOMAIN.onrender.com` with the actual Render backend hostname in both files.
- **Routing & Cache Rules:**
  1. `/api/:path*` rewrites externally to `https://REPLACE_WITH_RENDER_BACKEND_DOMAIN.onrender.com/api/:path*`.
  2. `/((?!api/|assets/|favicon\.ico|robots\.txt).*)` falls back to `/index.html` for React Router routes without intercepting `/api/*` or static assets (`/assets/*` also matches the filesystem prior to rewrites).
  3. `/api/(.*)` sets `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache`, matching Django's `ApiNoCacheMiddleware` so authenticated responses are never cached at the edge or browser.
  4. `trailingSlash` is intentionally omitted so Django's trailing-slash API URLs (`/api/auth/login/`, `/api/documents/`) are not altered by 308 redirects.

---

## 4. Render Configuration

- **Dockerfile ([Dockerfile](file:///c:/TrustVault/Dockerfile)):**
  - Single-stage `python:3.13-slim` runtime (zero Node.js/React build inside the backend container).
  - Installs [requirements.txt](file:///c:/TrustVault/backend/requirements.txt), copies `backend/`, runs `collectstatic --noinput` for WhiteNoise Django Admin/DRF static assets using a build-only placeholder secret (never persisted in image `ENV`), switches to unprivileged `appuser`, and starts `gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 60`.
  - Executes `python manage.py migrate --noinput` prior to `exec gunicorn` at container startup (since Render Free does not support `preDeployCommand`).
- **Blueprint ([render.yaml](file:///c:/TrustVault/render.yaml)):**
  - Provisioning a separate Render Free PostgreSQL database was removed to avoid its 30-day expiration; `DATABASE_URL` is provided as a secret pointing to Supabase PostgreSQL.
  - Preserves `healthCheckPath: /api/health/`, HTTPS proxy termination (`SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`), `SECURE_SSL_REDIRECT=True`, HSTS (`31536000`), `SessionAuthentication`, and `DatabaseCache` (`trustvault_cache`) fallback.

---

## 5. Supabase Database Assessment (Read-Only)

- **Existing Project State Verified (Read-Only):**
  - Querying the configured Supabase project's REST OpenAPI metadata (`GET /rest/v1/`) returned HTTP `200` with `definitions: []` and `paths: []` — **zero existing application tables in the `public` schema**.
  - Querying `GET /storage/v1/bucket` returned `[('trustvault-documents', 'public=False')]` — confirming the existing private storage bucket is intact and no production data or schemas were touched or migrated.
- **Connection Mode Recommendation — Supabase Session Pooler (IPv4, Port 5432):**
  - **Direct connection (`db.<ref>.supabase.co:5432`) is NOT recommended for Render Free/Standard** because Supabase Direct connections resolve to IPv6 by default (unless the paid IPv4 add-on is enabled), whereas Render outbound networking uses IPv4.
  - **Transaction Pooler (`aws-0-<region>.pooler.supabase.com:6543`) is NOT recommended here** because `psycopg` 3 uses server-side prepared statements and Django keeps persistent connections (`DB_CONN_MAX_AGE=60`).
  - **Supavisor Session Pooler (`aws-0-<region>.pooler.supabase.com:5432`, user `postgres.<project-ref>`) IS recommended:** It provides an IPv4 endpoint for Render, supports TLS (`sslmode=require`, enforced by `DB_SSL_REQUIRE=True`), supports `psycopg` 3 prepared statements, `DatabaseCache` (`trustvault_cache`), and `AuditLogManager.acquire_chain_lock()` (`SELECT pg_advisory_xact_lock(...)`).
- **Migration Compatibility & Security Hardening Before Migrating:**
  - All Django migrations (`accounts`, `documents`, `sharing`, `audit`, `admin`, `auth`, `contenttypes`, `sessions`) use standard PostgreSQL types (`UUID`, `BigAutoField`, `JSONB`, `INET`, partial `UniqueConstraint`, `CheckConstraint`, and `trustvault_cache`) and live cleanly in `public` without touching Supabase's internal schemas (`auth`, `storage`, `realtime`).
  - **CRITICAL Security Step Before Running Migrations on Supabase:** Because Supabase exposes tables created in `public` via PostgREST (`/rest/v1/`) to the project's `anon` role unless restricted, **disable Data API / remove `public` from Exposed Schemas in Supabase Dashboard (Project Settings -> Data API)** and/or enable RLS with no public policies / `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon, authenticated;` immediately upon migrating.

---

## 6. Cookie and CSRF Security Design

1. **Same-Origin Request Path:** Browser always communicates with `https://<vercel-app>.vercel.app/api/*` using relative `/api` in Axios (`withCredentials: true`).
2. **Host-Only Cookies:** [settings.py](file:///c:/TrustVault/backend/config/settings.py) explicitly enforces `SESSION_COOKIE_DOMAIN = None` and `CSRF_COOKIE_DOMAIN = None`. Django therefore omits `Domain=` from `Set-Cookie`, causing the browser to scope `sessionid` (`HttpOnly`, `SameSite=Lax`, `Secure`) and `csrftoken` (`HttpOnly=False`, `SameSite=Lax`, `Secure`) strictly to the Vercel origin.
3. **Proxy Forwarding:** Vercel's external rewrite forwards `Cookie`, `X-CSRFToken`, `Origin`, and `Referer` upstream to Render and forwards Django's `Set-Cookie` headers back to the browser.
4. **Origin Validation Without Broad CORS:** Because the browser sends `Origin: https://<vercel-app>.vercel.app` while Render sees `Host: <render-backend>.onrender.com`, Django requires **your exact Vercel origin** in `CSRF_TRUSTED_ORIGINS` (never use wildcards like `https://*.vercel.app`, which would trust arbitrary third-party Vercel apps). `CORS_ALLOWED_ORIGINS` defaults to `[]` in production (`DEBUG=False`) so cross-origin access stays closed.
5. **Session Persistence & Logout Invalidation:** `SESSION_ENGINE = "django.contrib.sessions.backends.db"` persists sessions across page refreshes; `LoginView` cycles the session key; `LogoutView` calls Django `logout()` (deleting the server session row and clearing the cookie) and records `USER_LOGOUT` in the hash-chained `AuditLog`.
6. **Zero API Caching:** Both Vercel (`vercel.json` headers on `/api/(.*)`) and Django (`ApiNoCacheMiddleware` + document views) enforce `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0`.

---

## 7. Environment Variables

### A. Vercel (Frontend Project Settings)

| Variable Name | Value / Purpose | Secret? |
|---|---|---|
| *(None required)* | Leave `VITE_API_BASE_URL` **unset** (or `/api`) so the Vite bundle makes same-origin `/api` requests through Vercel rewrites | No |

> Never add `DJANGO_SECRET_KEY`, `DATABASE_URL`, or `SUPABASE_SERVICE_ROLE_KEY` to Vercel environment variables.

### B. Render (Backend Web Service Environment)

| Variable Name | Description | Secret? |
|---|---|---|
| `DJANGO_SECRET_KEY` | Cryptographic signing key (`generateValue: true` in `render.yaml`) | **Yes** |
| `DJANGO_DEBUG` | `"False"` | No |
| `DATABASE_URL` | Supabase **Session Pooler** URI (`postgresql://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require`) | **Yes** |
| `DB_SSL_REQUIRE` | `"True"` | No |
| `DB_CONNECT_TIMEOUT` | `"5"` | No |
| `DB_CONN_MAX_AGE` | `"60"` | No |
| `CSRF_TRUSTED_ORIGINS` | Exact Vercel frontend origin (e.g., `https://<your-vercel-domain>.vercel.app`) | No |
| `CORS_ALLOWED_ORIGINS` | `""` (empty in production since Vercel proxies `/api`) | No |
| `DJANGO_ALLOWED_HOSTS` | Optional comma-separated hosts (`RENDER_EXTERNAL_HOSTNAME` is auto-added by Render) | No |
| `SESSION_COOKIE_SECURE` | `"True"` | No |
| `CSRF_COOKIE_SECURE` | `"True"` | No |
| `SECURE_SSL_REDIRECT` | `"True"` | No |
| `SESSION_COOKIE_AGE` | `"86400"` | No |
| `LOGIN_THROTTLE_RATE` | `"5/minute"` | No |
| `REDIS_URL` | Optional shared Redis cache URL (falls back to PostgreSQL `DatabaseCache` on `trustvault_cache`) | **Yes** |
| `DJANGO_LOG_LEVEL` | `"INFO"` | No |
| `SUPABASE_URL` | Supabase project API URL (`https://<project-ref>.supabase.co`) | No |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role key (backend-only) | **Yes** |
| `SUPABASE_STORAGE_BUCKET` | `"trustvault-documents"` | No |
| `MAX_UPLOAD_SIZE_BYTES` | `"26214400"` (25 MB) | No |

### C. Supabase (Project Configuration — Stored in Supabase, Referenced by Render Backend)

| Setting / Credential | Purpose | Secret? |
|---|---|---|
| `SUPABASE_URL` | Project REST/Storage URL | No |
| `SUPABASE_SERVICE_ROLE_KEY` | Full Storage API access for private bucket `trustvault-documents` (backend-only) | **Yes** |
| Database Password / Session Pooler URI | Postgres credential for `DATABASE_URL` on Render (backend-only) | **Yes** |
| Storage Bucket (`trustvault-documents`) | Private bucket (`public = false`) | No |
| Data API (`public` schema exposure) | Disabled / restricted from `anon` & `authenticated` before migrating Django tables | Setting |

---

## 8. Tests & Verification Results

All checks below ran locally after the final code edit:

- **Frontend Production Build (`cd C:\TrustVault\frontend && npm run build`):**
  - Passed (`vite v6.4.6 building for production... ✓ 120 modules transformed`, `dist/index.html 0.84 kB`, `dist/assets/index-B_Hlqn4T.css 25.22 kB`, `dist/assets/index-FvC-8NSg.js 389.79 kB`, built in `2.92s`).
- **Vercel Configuration & Dockerfile LF Validation:**
  - Verified valid JSON structure, `/api/:path*` rewrite priority, `no-store` `/api/(.*)` cache headers, and React Router SPA fallback regex separation in both [vercel.json](file:///c:/TrustVault/vercel.json) and [frontend/vercel.json](file:///c:/TrustVault/frontend/vercel.json).
  - Verified LF line endings on [Dockerfile](file:///c:/TrustVault/Dockerfile).
- **Django System & Migration Checks (`manage.py check`, `makemigrations --check --dry-run`):**
  - `System check identified no issues (0 silenced).` / `No changes detected`.
- **Django Deploy Check (`manage.py check --deploy` with `DJANGO_DEBUG=False`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `SECURE_SSL_REDIRECT=True`, test secret/host/Vercel origin):**
  - `System check identified no issues (0 silenced).`
- **Complete Backend Test Suite (`manage.py test -v 2` against local `test_trustvault`):**
  - **`Ran 56 tests in 186.141s — OK`**
  - Covers all Phase 2–5 authentication, IDOR, revocation, MIME/magic-byte validation, concurrency, and audit hash-chain tests plus all 6 production tests in [tests_production.py](file:///c:/TrustVault/backend/apps/accounts/tests_production.py) (including `test_vercel_proxy_session_csrf_and_no_cache_flow`).
- **Secret Scan:**
  - `Select-String` across tracked and untracked non-`.env` workspace files found `0` exposed secrets or database credentials.
- **Not Verified Locally:**
  - `docker` CLI is not installed on this Windows host, so Docker container build and Gunicorn startup on Linux remain unverified locally.
  - Live Vercel edge rewrites, live Render HTTPS container startup, and live Supabase Session Pooler connections require deployment and were not tested live.

---

## 9. Remaining Manual Steps

1. **Review & Approve Changes:** Review `git status` / `git diff` locally before approving any Git commit/push.
2. **Harden Supabase Data API (Before Migration):** In Supabase Dashboard -> **Project Settings -> Data API**, disable exposing the `public` schema via PostgREST (or revoke `anon`/`authenticated` privileges) so Django tables never become reachable over PostgREST.
3. **Deploy Render Backend First:** Connect the GitHub repo as a Render Blueprint/Docker service using [render.yaml](file:///c:/TrustVault/render.yaml), provide `DATABASE_URL` (Supabase **Session Pooler**, port `5432`), `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and initial `CSRF_TRUSTED_ORIGINS` (update once Vercel URL is assigned). Note the resulting `https://<actual-render-domain>.onrender.com` URL and verify `GET /api/health/` returns `200`.
4. **Update Rewrite Target & Deploy Vercel Frontend:** Replace `REPLACE_WITH_RENDER_BACKEND_DOMAIN.onrender.com` in [frontend/vercel.json](file:///c:/TrustVault/frontend/vercel.json) and [vercel.json](file:///c:/TrustVault/vercel.json) with the actual Render domain, deploy on Vercel with **Root Directory = `frontend`**, Framework = `Vite`, Build Command = `npm run build`, Output Directory = `dist`, and leave `VITE_API_BASE_URL` unset.
5. **Finalize `CSRF_TRUSTED_ORIGINS` on Render:** Set `CSRF_TRUSTED_ORIGINS=https://<actual-vercel-domain>.vercel.app` in Render Dashboard and verify live login, refresh persistence, CSRF protection, private document upload/view/download, share revocation, and logout over the Vercel URL.

---

## 10. Known Limitations

- **Supabase Free Plan Limits:** Supabase Free enforces a **500 MB database storage limit** and pauses projects after **7 days of inactivity** (waking a paused project takes ~1–2 minutes and will temporarily return 503 on `/api/health/` until active).
- **Render Free Plan Limits:** Render Free web services spin down after 15 minutes of inactivity (causing cold-start latency on the first request after idle).
- **Startup Migration Concurrency:** Running `migrate --noinput` at container startup suits single-instance Free tier deploys; upgrade to Render's `preDeployCommand` before scaling beyond 1 instance.
- **Vercel Preview Deployments:** Custom/preview `*.vercel.app` branch URLs are intentionally not trusted by CSRF (`https://*.vercel.app` would trust third-party tenants). Production CSRF trusts only explicit origin(s) listed in `CSRF_TRUSTED_ORIGINS`.
- **Docker Build & Live Edge Proxy Unverified Locally:** Local tests used Django `APIClient` proxy header simulation (`HTTP_ORIGIN`, `HTTP_HOST`, `HTTP_X_FORWARDED_PROTO`) and `FakeStorageService`; live Vercel edge forwarding and Docker/Gunicorn execution must be verified post-deploy.
