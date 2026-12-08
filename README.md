# TrustVault — Secure Document Sharing with Granular Access Control

TrustVault is a full-stack secure document-sharing application built with **React**, **Django REST Framework**, **PostgreSQL**, and **private Supabase Storage**. It addresses a common weakness in naive file-sharing apps—relying on frontend route guards or long-lived public/signed storage links—by enforcing live server-side authorization on every metadata, preview, download, share, and deletion request.

---

## Features

- **User Registration & Login:** Email-based accounts with UUID primary keys, Django password complexity validators (`min_length=10`), and PBKDF2 password hashing.
- **Server-Side Session Authentication:** Database-backed `HttpOnly` session cookies, automatic session key rotation on login, explicit CSRF protection (`CsrfViewMiddleware` + `csrf_protect`), and `5/minute` login rate limiting. Zero tokens stored in `localStorage`.
- **Private Document Uploads:** Validated uploads (`.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`, configurable 25 MB limit) with extension/MIME/magic-byte verification, SHA-256 checksums, path traversal sanitization, and private Supabase Storage keys.
- **Owner-Controlled Sharing:** Document owners can share files with specific registered users by email, list active recipients, update permissions, and revoke access without deleting the document.
- **`VIEW` & `DOWNLOAD` Permissions:**
  - `VIEW`: Allows metadata inspection and inline previewing of safe formats (`PDF`, `PNG`, `JPEG`, `TXT`), while blocking downloads and `.docx` attachment fallbacks (`403 Forbidden`).
  - `DOWNLOAD`: Allows metadata, inline viewing, and attachment downloads.
- **Immediate Revocation of Subsequent Access:** Revoking a share sets `is_active=False` in PostgreSQL; every subsequent API request to metadata, content, download, or shared listings is immediately denied (`404 Not Found`).
- **Tamper-Evident Audit Logging:** Append-only, SHA-256 hash-chained `AuditLog` recording auth, document, sharing, revocation, and denied-access events inside atomic transactions (with ORM/Admin mutation blocks and `AuditLog.verify_chain()`).
- **Sunset Plum & Warm Cream UI:** Editorial React interface featuring a landing page, live-data workspace dashboard, searchable/sortable **My Documents** library (Grid/List toggle), **Shared With Me** view, split-screen auth screens, and custom SVG/CSS animations respecting `prefers-reduced-motion`.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React (`^19.0.0`), Vite (`^6.0.0`), React Router (`^7.1.0`), Axios (`^1.7.9`), Plain CSS3 |
| **Backend** | Python 3.13, Django `6.1.4`, Django REST Framework `3.18.3`, `django-cors-headers` `4.9.0`, `python-dotenv` `1.2.4` |
| **Database** | PostgreSQL (`psycopg[binary]` `3.3.9`, `dj-database-url` `3.1.2`) |
| **Storage** | Supabase Storage (`supabase` `2.34.1`, private bucket, backend-only service-role access) |
| **Hosting (Planned)** | Render (application & PostgreSQL hosting), GitHub (version control) |

---

## Architecture

```mermaid
flowchart LR
    B["Browser (React 19 + Vite SPA)"] -->|"HTTPS + sessionid Cookie + X-CSRFToken"| API["Django REST Framework API"]
    API -->|"Session, Authorization, Sharing & Audit Chain"| PG[("PostgreSQL Database")]
    API -->|"Private Bucket Read/Write via Service Role Key"| SB[("Supabase Private Storage")]
```

1. **No Direct Storage Access:** The browser never communicates with Supabase Storage and never receives public or signed storage URLs.
2. **Backend-Mediated Delivery:** Every view (`/api/documents/<uuid>/content/`) and download (`/api/documents/<uuid>/download/`) authenticates the session, checks live ownership or active `DocumentShare` rows in PostgreSQL, fetches bytes from Supabase Storage, records an audit event, and streams the file with `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store...`.

---

## Project Structure

```text
TrustVault/
├── .gitignore
├── README.md
├── THREATS.md
├── PROMPTS.md
├── PHASE_5_SECURITY_AUDIT.md
├── PHASE_5_TEST_REPORT.md
├── PHASE_5_FRONTEND_DESIGN_REPORT.md
├── backend/
│   ├── .env.example
│   ├── manage.py
│   ├── requirements.txt
│   ├── config/
│   │   ├── settings.py
│   │   ├── urls.py
│   │   ├── wsgi.py
│   │   └── asgi.py
│   └── apps/
│       ├── accounts/        # Custom User model, auth views, throttles, tests
│       ├── documents/       # Document model, Supabase storage client, validators, tests
│       ├── sharing/         # DocumentShare model, access resolver, share APIs, tests
│       └── audit/           # Append-only hash-chained AuditLog model, utils, tests
└── frontend/
    ├── .env.example
    ├── index.html
    ├── package.json
    ├── vite.config.js       # Dev proxy (/api -> http://localhost:8000)
    └── src/
        ├── App.jsx
        ├── api/             # Axios client + auth, documents, sharing modules
        ├── components/      # Navbar, ProtectedRoute, modals, SVG illustrations, ScrollReveal
        ├── context/         # AuthContext (in-memory session user state)
        ├── pages/           # LandingPage, DashboardPage, MyDocumentsPage, SharedWithMePage, Login, Register, Profile
        ├── styles/          # global.css (Sunset Plum & Warm Cream design system)
        └── utils/           # formatters.js
```

---

## Prerequisites

- **Python** `3.13+` (tested with Python `3.13.3`)
- **Node.js** `20+` and **npm** (built with Node `v24.12.0` / npm `11.6.2`)
- **PostgreSQL** instance (local PostgreSQL 15+ or hosted PostgreSQL such as Render / Supabase Postgres)
- **Supabase Project** with a **private** Storage bucket
- **Git**

---

## Local Installation

### 1. Clone the repository
```powershell
git clone https://github.com/Jyothsna-190506/TrustVault.git
cd TrustVault
```

### 2. Set up the Python virtual environment
```powershell
cd backend
py -m venv venv
```
*(On macOS/Linux: `python3 -m venv venv`)*

### 3. Install backend requirements
```powershell
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```
*(On macOS/Linux: `./venv/bin/python -m pip install -r requirements.txt`)*

### 4. Configure `backend/.env`
Copy `backend/.env.example` to `backend/.env`:
```powershell
Copy-Item .env.example .env
```
Generate a strong `DJANGO_SECRET_KEY`:
```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```
Update `backend/.env` with your `DJANGO_SECRET_KEY`, PostgreSQL credentials, and Supabase private storage configuration (never commit `.env`).

### 5. Create PostgreSQL database
Create a database named `trustvault` in your PostgreSQL instance (or set `DATABASE_URL` in `backend/.env` to point to an existing PostgreSQL database).

### 6. Run Django migrations
```powershell
.\venv\Scripts\python.exe manage.py migrate
```

### 7. Start the Django backend
```powershell
.\venv\Scripts\python.exe manage.py runserver
```
The API runs at `http://127.0.0.1:8000` (health check: `GET /api/health/`).

### 8. Install frontend dependencies
In a second terminal from the repository root:
```powershell
cd frontend
npm install
```

### 9. Configure `frontend/.env` (Optional for local dev)
In local development, leaving `VITE_API_BASE_URL` unset routes `/api/*` requests through Vite's proxy (`frontend/vite.config.js` → `http://localhost:8000`), keeping session and CSRF cookies same-origin on `http://localhost:5173`. If deploying or overriding the API origin, copy `frontend/.env.example` to `frontend/.env` and set `VITE_API_BASE_URL`.

### 10. Start the Vite development server
```powershell
npm run dev
```
Open `http://localhost:5173/` in your browser.

---

## Supabase Configuration

1. Open your Supabase Dashboard → **Storage** and create a **private** bucket (e.g., `trustvault-documents`). Ensure **Public bucket** remains disabled.
2. Open **Project Settings → API** and copy the **Project URL** and **`service_role` secret key**.
3. Set these variables in `backend/.env` only:
   ```env
   SUPABASE_URL=https://your-project-ref.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=your-backend-only-service-role-key
   SUPABASE_STORAGE_BUCKET=trustvault-documents
   ```
4. **Never** place `SUPABASE_SERVICE_ROLE_KEY` in `frontend/.env` or expose it in client code. If credentials are missing, `SupabaseStorageService` fails closed with HTTP `503`.

---

## Testing & Verification

### Backend Checks & Tests (`c:\TrustVault\backend`)
```powershell
# Django system check
.\venv\Scripts\python.exe manage.py check

# Verify no unapplied model changes exist
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Run full test suite against PostgreSQL (50 tests)
.\venv\Scripts\python.exe manage.py test -v 2
```
*(Per [PHASE_5_TEST_REPORT.md](file:///c:/TrustVault/PHASE_5_TEST_REPORT.md), all **50 tests** pass: 14 in `apps.accounts`, 1 in `apps.audit`, 17 in `apps.documents`, 10 in `apps.sharing.tests`, and 8 in `apps.sharing.tests_phase5_security` including 3 multi-threaded PostgreSQL concurrency tests. Storage operations are mocked with `FakeStorageService` during automated tests.)*

### Frontend Production Build (`c:\TrustVault\frontend`)
```powershell
npm run build
```
*(Per [PHASE_5_FRONTEND_DESIGN_REPORT.md](file:///c:/TrustVault/PHASE_5_FRONTEND_DESIGN_REPORT.md), `vite build` succeeds cleanly with `120` modules transformed.)*

---

## Deployment (Planned Render Architecture)

> **Status:** Production deployment to Render is **planned** and has **not** been executed yet.

Target Render setup:
- **PostgreSQL Service:** Managed Render PostgreSQL instance connected via `DATABASE_URL` with `DB_SSL_REQUIRE=True`.
- **Backend Web Service (Django + DRF):**
  - Install production WSGI server (e.g., `gunicorn`, plus `whitenoise` if serving Django admin static files) when finalizing deployment configuration.
  - Set `DJANGO_DEBUG=False`, strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, and Supabase private storage credentials.
  - Run `python manage.py migrate` during deploy/release.
- **Frontend Static Site (Vite Build):**
  - Build command: `npm install && npm run build`; publish directory: `dist/`.
  - Note: Because `SESSION_COOKIE_SAMESITE` and `CSRF_COOKIE_SAMESITE` are configured as `"Lax"`, deploying frontend and backend behind the same site/domain (or reverse proxy for `/api`) avoids cross-site cookie blocking by browsers on separate `.onrender.com` hostnames.

---

## Security Notes

- **Server-Side Authorization:** Every document and sharing endpoint resolves permissions live from PostgreSQL via `resolve_document_access()` (`backend/apps/sharing/services.py`). Inaccessible or revoked documents return `404` to prevent existence disclosure; prohibited actions on identifiable shared documents return `403` and log `SHARE_ACCESS_DENIED`.
- **Session & CSRF Protection:** Server-side DB sessions (`HttpOnly`, `SameSite=Lax`), session key rotation on login, login rate throttling (`5/minute`), and `@csrf_protect` on all unsafe endpoints—including registration and login.
- **Private Storage & File Hardening:** Uploads validate extension, MIME type, actual file signatures, and chunked size before storage. Downloads stream via Django with `X-Content-Type-Options: nosniff` and `no-store` cache headers.
- **Append-Only Audit Trail:** `AuditLog` blocks ORM updates/deletes and chains SHA-256 hashes under a PostgreSQL advisory transaction lock (`acquire_chain_lock`) ordered before row locks to prevent deadlocks.

For full threat analysis, see [THREATS.md](file:///c:/TrustVault/THREATS.md) and [PHASE_5_SECURITY_AUDIT.md](file:///c:/TrustVault/PHASE_5_SECURITY_AUDIT.md).

---

## Limitations

- **Previously Downloaded Files Cannot Be Recalled:** Once an authorized `DOWNLOAD` recipient downloads a file to their device, revoking their share immediately blocks all future API access, but cannot delete copies already saved locally.
- **Signed URL Limitation (Not Used):** TrustVault currently proxies all content through Django and does not issue signed URLs. If signed URLs are added in a future phase, they remain valid until expiration unless explicitly revocable by the storage provider.
- **In-Flight Streaming Window:** Authorization is checked against PostgreSQL before fetching bytes from Supabase; an already-authorized request actively transferring bytes at the exact instant of revocation can finish that single transfer, while all subsequent requests are denied (`404`).
- **Audit Log Explorer Not Yet Exposed in API/UI:** Audit logs are recorded in PostgreSQL and protected in Django Admin (read-only), with `AuditLog.verify_chain()` available programmatically, but an owner/admin audit log API endpoint and UI view are not yet implemented.
- **Per-Process Throttle Cache:** `LoginRateThrottle` uses Django's default `LocMemCache`; multi-worker production hosting should configure a shared Redis or database cache.
- **Automated Storage Mocking & Manual Browser Testing:** Backend automated tests use an in-memory `FakeStorageService`, and interactive browser/mobile verification of the Sunset Plum UI remains a manual step (see [PHASE_5_FRONTEND_DESIGN_REPORT.md](file:///c:/TrustVault/PHASE_5_FRONTEND_DESIGN_REPORT.md)).
