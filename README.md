# Vaultora — Secure Document Access & Governance

**Vaultora** is a deployed full-stack secure document-sharing and governance platform built with **React 19 + Vite**, **Django + Django REST Framework**, **PostgreSQL (Supabase)**, and **Supabase Private Storage**, hosted across **Vercel** (frontend & `/api` same-origin proxy) and **Render** (Docker/Gunicorn backend).

Instead of relying on frontend route guards or long-lived public/signed storage URLs, Vaultora enforces live server-side authorization against PostgreSQL on every metadata lookup, inline preview, download, share update, revocation, and deletion, while proxying all file bytes exclusively through Django.

---

## Live Deployment URLs

- **Frontend (Vercel):** https://trust-vault-gilt.vercel.app/
- **Vercel-Proxied API Health Endpoint:** https://trust-vault-gilt.vercel.app/api/health/
- **Direct Render Backend Health Endpoint:** https://trustvault-api-wj3u.onrender.com/api/health/

*(Repository name [`Jyothsna-190506/TrustVault`](https://github.com/Jyothsna-190506/TrustVault), local directory `C:\TrustVault`, Render service `trustvault-api`, and Supabase bucket `trustvault-documents` retain their original infrastructure identifiers while the user-facing web application is branded **Vaultora**.)*

---

## Key Features & Security Controls

- **Server-Side Authentication & Sessions:**
  - Email-based user accounts (`accounts.User` with UUIDv4 primary keys), PBKDF2 password hashing, and Django password validators (`min_length=10`, similarity, common, numeric checks).
  - Database-backed server-side sessions (`django.contrib.sessions.backends.db`), host-only cookies (`SESSION_COOKIE_DOMAIN = None`, `HttpOnly`, `SameSite=Lax`, `Secure`), automatic session key rotation (`cycle_key()`) on login, and full server-side session invalidation on logout. Zero auth tokens or session IDs are stored in `localStorage` or `sessionStorage`.
- **CSRF & Brute-Force Protection:**
  - `@method_decorator(csrf_protect, name="dispatch")` and/or DRF `SessionAuthentication` enforce CSRF tokens across all state-changing endpoints (`register`, `login`, `logout`, `profile`, `upload`, `share`, `revoke`, `delete`), validated against strict `CSRF_TRUSTED_ORIGINS` without broad `CORS_ALLOWED_ORIGINS` in production.
  - `LoginRateThrottle` enforces `5/minute` login throttling backed by `RedisCache` (when `REDIS_URL` is configured) or PostgreSQL `DatabaseCache` (`trustvault_cache`) in production so limits remain consistent across Gunicorn workers.
- **Private-by-Default Document Uploads:**
  - Strict validation in `backend/apps/documents/validators.py` enforces an executable extension denylist, explicit extension allowlist (`.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`), extension-to-MIME matching, chunked 25 MB size enforcement (`MAX_UPLOAD_SIZE_BYTES`), magic-byte / DOCX-ZIP / UTF-8 structure validation, filename sanitization, and SHA-256 checksum computation.
  - Files are stored inside a **private** Supabase Storage bucket (`trustvault-documents`) under unpredictable `<user_id>/<uuid><ext>` paths. Public URLs and signed URLs are never generated or exposed.
- **Owner-Controlled `VIEW` and `DOWNLOAD` Permissions:**
  - Owners grant access strictly to registered active Vaultora users by email, inspect active recipients, switch `VIEW` ↔ `DOWNLOAD`, or revoke access at any time without deleting the underlying document.
  - `VIEW` allows metadata and inline preview of safe formats (`PDF`, `PNG`, `JPEG`, `TXT`), while rejecting `/download/`, `?download=true`, `?disposition=attachment`, and non-inline `.docx` attachment fallbacks (`403 Forbidden`).
- **Immediate Revocation & IDOR Protection:**
  - Revoking a share (`DELETE /api/shares/<uuid>/`) atomically sets `is_active=False` in PostgreSQL. Every subsequent metadata, view, download, or share request is denied (`404 Not Found`) and logged (`SHARE_ACCESS_DENIED`).
  - Unauthenticated requests to protected endpoints fail closed (`403`), and unauthorized UUID lookups return non-disclosing `404` responses.
- **Tamper-Evident Audit Logging:**
  - Append-only `AuditLog` entries (`USER_REGISTERED`, `USER_LOGIN`, `LOGIN_FAILED`, `USER_LOGOUT`, `DOCUMENT_UPLOADED`, `DOCUMENT_VIEWED`, `DOCUMENT_DOWNLOADED`, `DOCUMENT_DELETED`, `DOCUMENT_SHARED`, `DOCUMENT_SHARE_PERMISSION_CHANGED`, `DOCUMENT_SHARE_REVOKED`, `SHARED_DOCUMENT_VIEWED`, `SHARED_DOCUMENT_DOWNLOADED`, `SHARE_ACCESS_DENIED`) record actor, document snapshots, target user, client IP, user agent, and timestamp.
  - Entries chain SHA-256 hashes (`previous_hash` → `entry_hash`) under PostgreSQL transaction advisory locks (`pg_advisory_xact_lock`) ordered before row locks (`select_for_update`), with ORM/QuerySet/Admin mutation blocks and programmatic `AuditLog.verify_chain()` verification.
- **Zero API Response Caching:**
  - Both Vercel edge rules (`/api/(.*)`) and Django `ApiNoCacheMiddleware` enforce `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache` on API responses.

---

## Architecture & Technology Stack

### Architecture Overview

```mermaid
flowchart LR
    B["Browser (Vaultora React 19 + Vite SPA)"] -->|"Same-origin HTTPS + Host-only Cookies (sessionid, csrftoken) + X-CSRFToken"| V["Vercel Edge Network (/api/(.*) Rewrite Proxy, no-store)"]
    V -->|"HTTPS Forwarded Cookie, Origin & CSRF Headers"| R["Render Web Service (Docker / Python 3.13 / Gunicorn / Django + DRF + WhiteNoise)"]
    R -->|"TLS (sslmode=require) via Supavisor Session Pooler (IPv4 Port 5432)"| PG[("Supabase PostgreSQL (Data API Disabled)")]
    R -->|"Private Bucket Read/Write via Service Role Key"| SB[("Supabase Private Storage (trustvault-documents)")]
```

### Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React `19.0.0`, Vite `6.4.6` (`^6.0.0`), React Router `^7.1.0`, Axios `^1.7.9`, Plain CSS3 (Sunset Plum & Warm Cream editorial UI) |
| **Backend** | Python `3.13`, Django `6.1.4`, Django REST Framework `3.18.3`, Gunicorn `27.0.1`, WhiteNoise `6.12.0`, `django-cors-headers` `4.9.0`, `python-dotenv` `1.2.4`, `redis` `8.2.0` |
| **Database** | PostgreSQL via Supabase (Supavisor Session Pooler IPv4 port `5432`, `psycopg[binary]` `3.3.9`, `dj-database-url` `3.1.2`) |
| **Storage** | Supabase Storage (`supabase` `2.34.1`, private bucket `trustvault-documents`, backend-only service-role key) |
| **Hosting** | Vercel (Frontend SPA + `/api/(.*)` proxy), Render (`trustvault-api` Docker Web Service), GitHub (`main`) |

---

## Project Structure

```text
TrustVault/
├── .dockerignore
├── .gitignore
├── Dockerfile                            # Backend-only Python 3.13 + Gunicorn + WhiteNoise image
├── render.yaml                           # Render Docker service blueprint (trustvault-api)
├── vercel.json                           # Root Vercel config (/api/(.*) rewrite + SPA fallback + no-store headers)
├── README.md
├── THREATS.md
├── PROMPTS.md
├── PHASE_5_SECURITY_AUDIT.md
├── PHASE_5_TEST_REPORT.md
├── PHASE_5_FRONTEND_DESIGN_REPORT.md
├── PHASE_6A_PRODUCTION_READINESS_REPORT.md
├── PHASE_6B_VERCEL_RENDER_SUPABASE_REPORT.md
├── backend/
│   ├── .env.example
│   ├── manage.py
│   ├── requirements.txt
│   ├── config/
│   │   ├── settings.py                   # Fail-closed DRF, DB/Redis cache tiers, host-only cookies, SSL proxy headers
│   │   ├── urls.py                       # /api/health/, /api/auth/, /api/documents/, /api/shares/, /admin/
│   │   ├── wsgi.py
│   │   └── asgi.py
│   └── apps/
│       ├── accounts/                     # Custom UUID User, auth/profile views, LoginRateThrottle, ApiNoCacheMiddleware, cache migration, production tests
│       ├── documents/                    # Document model, SupabaseStorageService, upload/magic-byte validators, proxy views
│       ├── sharing/                      # DocumentShare model, live access resolver, sharing views, Phase 5 security/concurrency tests
│       └── audit/                        # Append-only hash-chained AuditLog model, client IP/UA helpers, read-only admin
└── frontend/
    ├── .env.example
    ├── index.html                        # Vaultora metadata & favicon link
    ├── package.json
    ├── vercel.json                       # Mirrors root Vercel config for Root Directory = frontend
    ├── vite.config.js                    # Local dev proxy (/api -> http://localhost:8000)
    ├── public/
    │   └── favicon.svg                   # Vaultora Sunset Plum + Caramel SVG icon
    └── src/
        ├── App.jsx
        ├── api/                          # Axios client (baseURL=/api, withCredentials, CSRF helper) + auth, documents, sharing modules
        ├── components/                   # Navbar, ProtectedRoute, DocumentPreviewModal, ShareDocumentModal, UploadDocumentModal, VaultIllustrations, ScrollReveal
        ├── context/                      # AuthContext (in-memory session state)
        ├── pages/                        # LandingPage, DashboardPage, MyDocumentsPage, SharedWithMePage, LoginPage, RegisterPage, ProfilePage
        ├── styles/                       # global.css (Sunset Plum & Warm Cream editorial styles)
        └── utils/                        # formatters.js
```

---

## Local Setup Instructions

### Prerequisites
- **Python** `3.13+`
- **Node.js** `20+` and **npm**
- **PostgreSQL** `15+` (local instance for development and isolated test databases)
- **Supabase Project** with a **private** Storage bucket (`trustvault-documents`)

### 1. Clone the Repository
```powershell
git clone https://github.com/Jyothsna-190506/TrustVault.git
cd TrustVault
```

### 2. Configure and Start the Django Backend
```powershell
cd backend
py -m venv venv
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```
*(On macOS/Linux: `python3 -m venv venv` and `./venv/bin/python ...`)*

Edit `backend/.env` with your local PostgreSQL settings, a generated `DJANGO_SECRET_KEY`:
```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```
and your Supabase Storage credentials (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_STORAGE_BUCKET=trustvault-documents`). Never commit `backend/.env` or place `SUPABASE_SERVICE_ROLE_KEY` in `frontend/`.

Create the local `trustvault` PostgreSQL database, apply migrations, and start the backend:
```powershell
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py runserver
```

### 3. Configure and Start the React Frontend
In a second terminal:
```powershell
cd frontend
npm install
npm run dev
```
Leave `VITE_API_BASE_URL` unset in local dev (and Vercel production) so Axios sends relative requests to `/api`, proxied locally by [vite.config.js](file:///c:/TrustVault/frontend/vite.config.js) to `http://localhost:8000`. Open `http://localhost:5173/`.

---

## Deployment Architecture (Vercel + Render + Supabase)

1. **Vercel Frontend (`Root Directory: frontend`, Framework: `Vite`, Build: `npm run build`, Output: `dist`):**
   - [frontend/vercel.json](file:///c:/TrustVault/frontend/vercel.json) (and matching root [vercel.json](file:///c:/TrustVault/vercel.json)) proxies `/api/(.*)` to `https://trustvault-api-wj3u.onrender.com/api/$1` with `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0`, and falls back non-API/non-asset routes to `/index.html`.
   - `VITE_API_BASE_URL` stays unset so browser API calls remain same-origin on `https://trust-vault-gilt.vercel.app`, keeping host-only `sessionid` and `csrftoken` cookies scoped cleanly to the Vercel origin.
2. **Render Backend (`trustvault-api`):**
   - Built from [Dockerfile](file:///c:/TrustVault/Dockerfile) using [render.yaml](file:///c:/TrustVault/render.yaml) (`python:3.13-slim`, Gunicorn + WhiteNoise, `healthCheckPath: /api/health/`).
   - Configured via Render Dashboard secrets/env vars (`DJANGO_SECRET_KEY`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `CSRF_TRUSTED_ORIGINS=https://trust-vault-gilt.vercel.app`, `CORS_ALLOWED_ORIGINS=""`, `DJANGO_DEBUG="False"`, `DB_SSL_REQUIRE="True"`, `SESSION_COOKIE_SECURE="True"`, `CSRF_COOKIE_SECURE="True"`, `SECURE_SSL_REDIRECT="True"`).
3. **Supabase Database & Storage:**
   - Render connects to Supabase PostgreSQL over IPv4 via the **Supavisor Session Pooler** (port `5432`, `sslmode=require`).
   - Supabase **Data API** (`public` schema PostgREST exposure) is disabled in the Supabase Dashboard (`GET /rest/v1/` returns `503`), and bucket `trustvault-documents` remains private (`public=False`).

---

## Testing & Verification

### Automated Backend Checks & Tests (`C:\TrustVault\backend`)
```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe manage.py test -v 2
```
- Verified **56 automated tests passing** against local PostgreSQL (`Ran 56 tests in 141.181s — OK` at pre-commit `cdf6b16`; backend application code remained unchanged through `21a72ae`):
  - `apps.accounts.tests` (14): registration, login, session rotation, CSRF, logout, rate throttling, profile immutability, audit events.
  - `apps.accounts.tests_production` (6): `/api/health/`, SPA vs `/api/` & `/admin/` routing, PostgreSQL `DatabaseCache` login throttling, `DEBUG=False` fail-closed env enforcement, WhiteNoise assets, and Vercel proxy origin/CSRF/no-cache cookie flow.
  - `apps.audit.tests` (1): ORM/QuerySet immutability & hash-chain verification.
  - `apps.documents.tests` (17): private uploads, MIME/magic-byte validation, path traversal sanitization, headers, isolation, deletion (`FakeStorageService`).
  - `apps.sharing.tests` (10) & `apps.sharing.tests_phase5_security` (8): `VIEW`/`DOWNLOAD` enforcement, immediate revocation, IDOR non-disclosure, SQL audit tamper detection, and 3 multi-threaded PostgreSQL concurrency tests.

### Frontend Production Build (`C:\TrustVault\frontend`)
```powershell
npm run build
```
- Verified at `21a72ae`: `✓ 120 modules transformed. ✓ built in 3.25s` producing `dist/favicon.svg`, `dist/index.html`, and hashed JS/CSS assets with zero remaining user-visible `TrustVault` branding strings.

### Non-Destructive Live Checks Verified
- `GET https://trust-vault-gilt.vercel.app/` (`200`) and `/dashboard` (`200`).
- `GET https://trust-vault-gilt.vercel.app/api/health/` (`200` `{"status": "ok", "service": "trustvault-api", "database": "ok"}`) confirming end-to-end Vercel proxy → Render → Supabase PostgreSQL connectivity.
- `GET https://trust-vault-gilt.vercel.app/api/auth/csrf/` (`200`, host-only `csrftoken` cookie with `SameSite=Lax; Secure`), unauthenticated `GET /api/auth/me/` & `/api/documents/` (`403`), and live Origin CSRF check rejecting `https://evil.example` while accepting `https://trust-vault-gilt.vercel.app`.
- Zero secrets or credentials present in tracked Git files or the live Vite production JS bundle.

---

## Limitations

- **Previously Downloaded Copies Cannot Be Recalled:** Once an authorized recipient with `DOWNLOAD` permission downloads a file to their device, revoking their share immediately denies all subsequent metadata, view, and download requests through **Vaultora**, but cannot delete copies already saved on the recipient's device.
- **No Malware or Macro Scanning / DOCX Decompression Cap:** Upload validation checks extensions, MIME types, magic bytes, DOCX archive structure, UTF-8 text validity, and 25 MB compressed upload size, but does not run antivirus/Content Disarm & Reconstruction (CDR) scanning or inspect uncompressed DOCX entry ratios.
- **Database-Level Audit Trigger Not Configured:** `AuditLog` blocks edits/deletes across Django ORM, QuerySet, Model, and Django Admin layers and `AuditLog.verify_chain()` detects tampering, but a PostgreSQL `BEFORE UPDATE OR DELETE` trigger blocking direct SQL mutations inside the DB engine is not yet installed.
- **Audit Log Explorer UI Not Exposed:** Audit events are stored in PostgreSQL and inspectable read-only in Django Admin (`/admin/`), with no end-user/admin React explorer view yet.
- **No `Content-Security-Policy` Header & Unverified Live Authenticated E2E Browser Pass:** A `Content-Security-Policy` header is not yet configured; live browser console rendering, download-time SHA-256 re-verification, and authenticated upload/share/revocation flows in production remain manual verification items (automated backend storage tests use `FakeStorageService`).
- **Free-Tier Hosting Constraints:** Supabase Free (500 MB database limit, pauses after 7 days of inactivity) and Render Free (inactivity spin-down cold starts) apply to the live hosted environment.
