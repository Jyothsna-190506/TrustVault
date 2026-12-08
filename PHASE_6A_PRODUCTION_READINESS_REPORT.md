# TrustVault — Phase 6A Production Readiness Report

**Project Path:** `C:\TrustVault`  
**Selected Architecture:** Option 1 — Single-Origin Render Web Service (`runtime: docker`, Multi-Stage Dockerfile)  
**Region:** `oregon` (both `trustvault` web service and `trustvault-db` PostgreSQL)  
**Status:** Repository prepared and verified locally; **not committed, pushed, or deployed yet**.

---

## 1. Changes Made

| File | Action | Purpose |
|---|---|---|
| [Dockerfile](file:///c:/TrustVault/Dockerfile) | Created | Multi-stage build: Stage 1 (`node:24-slim`) runs `npm ci && npm run build`; Stage 2 (`python:3.13-slim`) installs `backend/requirements.txt`, copies Django backend and `frontend/dist`, runs `collectstatic`, drops root to `appuser`, and runs `migrate --noinput` + `gunicorn` bound to `0.0.0.0:${PORT:-8000}` |
| [.dockerignore](file:///c:/TrustVault/.dockerignore) | Created | Excludes `.git`, `.env` / `**/.env`, `backend/venv`, `backend/staticfiles`, `frontend/node_modules`, `frontend/dist`, and `*.md` from Docker build context |
| [render.yaml](file:///c:/TrustVault/render.yaml) | Created | Render Blueprint (`runtime: docker`, `region: oregon`) provisioning separate `trustvault-db` PostgreSQL database + `trustvault` Docker web service with `/api/health/` check and secure defaults |
| [backend/requirements.txt](file:///c:/TrustVault/backend/requirements.txt) | Modified | Added `gunicorn==27.0.1`, `whitenoise==6.12.0`, and `redis==8.2.0` |
| [backend/config/settings.py](file:///c:/TrustVault/backend/config/settings.py) | Modified | Configured `WhiteNoiseMiddleware`, `STORAGES` (`CompressedStaticFilesStorage`), `FRONTEND_DIST_DIR` (`WHITENOISE_ROOT`), `RENDER_EXTERNAL_HOSTNAME` support for `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` / `CORS_ALLOWED_ORIGINS`, tiered `CACHES` (`RedisCache` → `DatabaseCache` → `LocMemCache`), and stdout/stderr `LOGGING` |
| [backend/config/urls.py](file:///c:/TrustVault/backend/config/urls.py) | Modified | Updated `/api/health/` to verify PostgreSQL (`SELECT 1`) and added `SpaIndexView` catch-all (`^(?!api/|admin/|static/|assets/).*$`) serving `frontend/dist/index.html` with `Cache-Control: no-cache, no-store, must-revalidate` and `X-Content-Type-Options: nosniff` |
| [backend/apps/accounts/migrations/0002_create_cache_table.py](file:///c:/TrustVault/backend/apps/accounts/migrations/0002_create_cache_table.py) | Created | Migration creating `trustvault_cache` table in PostgreSQL for shared multi-worker `DatabaseCache` throttling |
| [backend/apps/accounts/tests_production.py](file:///c:/TrustVault/backend/apps/accounts/tests_production.py) | Created | Added 5 automated tests verifying `/api/health/`, SPA vs. `/api/` & `/admin/` routing, `DatabaseCache` throttling, production env enforcement (`DJANGO_DEBUG=False`), and WhiteNoise asset/static serving |
| [backend/.env.example](file:///c:/TrustVault/backend/.env.example) | Modified | Documented `SECURE_SSL_REDIRECT`, `REDIS_URL`, `RENDER_EXTERNAL_HOSTNAME`, and `DJANGO_LOG_LEVEL` |

---

## 2. Deployment Architecture

```text
Browser ──(HTTPS, Same-Origin Session + CSRF Cookies)──▶ Render Docker Web Service (Gunicorn + Django + WhiteNoise)
                                                           ├── /                 ──▶ React SPA (/app/frontend/dist/index.html)
                                                           ├── /assets/*         ──▶ Vite JS/CSS bundles (WhiteNoise)
                                                           ├── /static/*         ──▶ Django Admin assets (WhiteNoise)
                                                           └── /api/*            ──▶ Django REST Framework API
                                                                                       ├──▶ Render PostgreSQL (trustvault-db, oregon)
                                                                                       └──▶ Supabase Private Storage (trustvault-documents)
```

- **Why Multi-Stage Docker Single-Origin:**
  1. Guarantees exact **Node.js 24** (`node:24-slim`) for `npm ci && npm run build` and **Python 3.13** (`python:3.13-slim`) for Django + Gunicorn in one reproducible container—eliminating native Python runtime Node/npm availability mismatches.
  2. Serving both the React SPA and `/api/*` from one Render Web Service keeps cookies strictly **first-party and same-origin**, preserving `SameSite=Lax`, `HttpOnly`, and `Secure` across all browsers without requiring a custom domain.
- **Session & CSRF Settings Preserved:** `SESSION_ENGINE = "django.contrib.sessions.backends.db"`, `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `CSRF_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True`, `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`, `SECURE_SSL_REDIRECT = True`, and HSTS (`31536000`).

---

## 3. Production Environment Variables

*(Names and descriptions only—no real secret values are stored or shown.)*

| Variable Name | Description | Secret? |
|---|---|---|
| `DJANGO_SECRET_KEY` | Cryptographic signing key (`generateValue: true` in `render.yaml`) | **Yes** |
| `DJANGO_DEBUG` | Must be `"False"` in production | No |
| `DJANGO_ALLOWED_HOSTS` | Optional comma-separated hostnames (`RENDER_EXTERNAL_HOSTNAME` is auto-added) | No |
| `RENDER_EXTERNAL_HOSTNAME` | Automatically populated by Render; added to `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `CORS_ALLOWED_ORIGINS` | No |
| `DATABASE_URL` | Managed Render PostgreSQL internal connection string (`fromDatabase` in `render.yaml`) | **Yes** |
| `DB_SSL_REQUIRE` | `"True"` to enforce PostgreSQL TLS (`sslmode=require`) | No |
| `DB_CONNECT_TIMEOUT` | PostgreSQL connection timeout in seconds (`"5"`) | No |
| `SESSION_COOKIE_SECURE` | `"True"` in HTTPS production | No |
| `CSRF_COOKIE_SECURE` | `"True"` in HTTPS production | No |
| `SECURE_SSL_REDIRECT` | `"True"` behind Render TLS proxy | No |
| `SESSION_COOKIE_AGE` | Session lifetime in seconds (`"86400"` = 24h) | No |
| `LOGIN_THROTTLE_RATE` | DRF login throttle rate (`5/minute`) | No |
| `REDIS_URL` | Optional Render Redis connection URL for shared in-memory throttling | **Yes** |
| `DJANGO_LOG_LEVEL` | Production console log level (`INFO`) | No |
| `SUPABASE_URL` | Supabase project API URL (backend-only) | No |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role key for private bucket operations (backend-only; never in frontend) | **Yes** |
| `SUPABASE_STORAGE_BUCKET` | Private Supabase Storage bucket name (`trustvault-documents`) | No |
| `MAX_UPLOAD_SIZE_BYTES` | Maximum upload size in bytes (`"26214400"` = 25 MB) | No |

Frontend environment variables: `VITE_API_BASE_URL` is intentionally **unset** in single-origin builds so Axios uses relative `/api` requests. Zero secrets exist in `frontend/`.

---

## 4. Login Throttle Strategy

- **Tier 1 — Redis (`REDIS_URL` set):** Uses `django.core.cache.backends.redis.RedisCache` (`redis==8.2.0`) for shared low-latency multi-worker throttling across Gunicorn workers.
- **Tier 2 — PostgreSQL `DatabaseCache` (`DEBUG=False` and `REDIS_URL` unset):** Uses `django.core.cache.backends.db.DatabaseCache` backed by table `trustvault_cache` (created via [0002_create_cache_table.py](file:///c:/TrustVault/backend/apps/accounts/migrations/0002_create_cache_table.py)). Prevents login throttling from weakening across multiple Gunicorn workers (`--workers 2`) when Redis is not attached.
- **Tier 3 — Local Dev (`DEBUG=True`):** Uses `LocMemCache`.

---

## 5. Database, Migration Strategy & Storage Configuration

- **Separate Production Database:** `render.yaml` provisions a dedicated Render PostgreSQL database (`trustvault-db`, `region: oregon`) separate from your local/dev database. Your existing local database was **not** modified or migrated (`manage.py showmigrations accounts` confirms `0002_create_cache_table` remains `[ ]` locally).
- **Production Migration Strategy & Limitations:**
  - Render's `preDeployCommand` is only supported on paid plans, whereas `render.yaml` currently targets `plan: free`.
  - Therefore, [Dockerfile](file:///c:/TrustVault/Dockerfile) executes `python manage.py migrate --noinput && exec gunicorn ...` at container startup using the live runtime `DATABASE_URL`.
  - **Limitations:** Because migrations run in container startup rather than a pre-deploy step, scaling to multiple simultaneous web instances (`numInstances > 1`) on a paid plan should first move `python manage.py migrate --noinput` to Render's `preDeployCommand` to prevent concurrent startup migration runs; additionally, failed migrations will fail container boot (triggering Render health-check rollback to the prior healthy release).
- **Private Supabase Storage:** Remains backend-only via [storage.py](file:///c:/TrustVault/backend/apps/documents/storage.py). Bucket `trustvault-documents` stays **private**; TrustVault never creates public or signed URLs.

---

## 6. Verification & Test Results

All checks ran locally after the final edit:

- **Frontend production build (`npm run build`):**
  - `vite v6.4.6 building for production... ✓ 120 modules transformed. ✓ built in 2.70s` (`dist/index.html`, `dist/assets/index-B_Hlqn4T.css`, `dist/assets/index-FvC-8NSg.js`)
- **Django system check (`manage.py check`):**
  - `System check identified no issues (0 silenced).`
- **Django deployment check (`manage.py check --deploy` with `DJANGO_DEBUG=False` and test secret/host):**
  - `System check identified no issues (0 silenced).`
- **Migration consistency check (`manage.py makemigrations --check --dry-run`):**
  - `No changes detected`
- **Complete backend test suite (`manage.py test -v 2` against `test_trustvault`):**
  - **`Ran 55 tests in 322.658s — OK`**
  - Includes all 50 Phase 2–5 tests plus all 5 tests in [tests_production.py](file:///c:/TrustVault/backend/apps/accounts/tests_production.py) (health check DB check, SPA vs. `/api/` & `/admin/` isolation, `DatabaseCache` `5/minute` throttling, production env enforcement, and WhiteNoise asset/static serving).
- **Docker CLI availability:**
  - `docker` CLI is **not installed** on this Windows host, so `docker build` and container runtime execution (`gunicorn` inside Linux) remain **unverified locally** and will be verified during Render deployment.

---

## 7. Remaining Manual Steps

1. **Review & Commit:** Inspect `git diff` / `git status` and approve committing and pushing these Phase 6A changes to `origin/main`.
2. **Deploy Render Blueprint:**
   - In Render Dashboard → **New + → Blueprint**, connect `Jyothsna-190506/TrustVault` (`main` branch).
   - Provide the secret environment variables marked `sync: false`: `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (and optionally `REDIS_URL` if attaching Render Redis).
3. **Verify Live Container & Functional Tests (Step 7):**
   - Confirm Render Docker build succeeds, `migrate` + `gunicorn` start cleanly, and `GET /api/health/` returns `200`.
   - Run all Step 7 auth, upload, private storage, `VIEW`/`DOWNLOAD`, immediate revocation, IDOR, CSRF, and audit-chain tests against the deployed HTTPS URL.

---

## 8. Known Limitations

- **Local Docker & Gunicorn Build Unverified:** Docker is not installed on the local Windows machine, and Gunicorn is Linux-only; container build and Gunicorn process startup will be verified on Render.
- **Startup Migration Concurrency:** Startup migrations in `CMD` suit single-instance `plan: free` deployments; move `migrate` to `preDeployCommand` if upgrading to a multi-instance paid plan.
- **Render Free Tier Behavior:** Render free web services spin down after inactivity (cold start delay) and Render free PostgreSQL databases are subject to Render plan lifecycle limits.
- **DatabaseCache Cleanup:** `DatabaseCache` stores throttle counters in PostgreSQL (`trustvault_cache`); high-traffic deployments should attach Render Redis (`REDIS_URL`).
- **Mocked Storage in Automated Tests:** Automated unit/integration tests use `FakeStorageService`; live Supabase Storage transfer is verified post-deploy.
