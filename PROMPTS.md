# Vaultora — AI Development and Engineering Log

**Product Name:** Vaultora — *Secure Document Access & Governance*

**Repository:** `Jyothsna-190506/TrustVault` (`C:\TrustVault`)

**Development Model:** Phased, developer-gated AI-assisted engineering with read-only audits, PostgreSQL/Vite test verification, and manual Git commit/deployment approvals at every milestone.

> **Transparency Note:** The entries below summarize engineering tasks, prompt goals, constraints, architectural decisions, and observed verification results across the repository's actual commit history (`19a5cac` through `21a72ae`) and final pre-submission updates. They are structured engineering summaries rather than verbatim prompt transcripts; no commits, tests, or features have been fabricated. AI-assisted outputs were reviewed and verified by the developer before each commit.

---

## Phase 1: Project Foundation (`19a5cac`)

- **Summary Objective:** Scaffold the modular Django + DRF + PostgreSQL backend (`accounts`, `documents`, `sharing`, `audit`) and React 19 + Vite + Axios frontend with environment templates and initial schema definitions without prematurely building full features.
- **Key Deliverables:** Custom email-authenticated `User` (UUID PK), `Document`, `DocumentShare` (partial unique & self-share constraints), and `AuditLog` models; DRF fail-closed defaults (`SessionAuthentication`, `IsAuthenticated`); Vite `/api` dev proxy and Axios CSRF setup.
- **Architectural Note:** Added `DB_CONNECT_TIMEOUT` (5s default) so offline Django checks fail fast when local PostgreSQL is stopped; developer provisioned `backend/.env` and applied `0001_initial` migrations locally.

---

## Phase 2: Authentication and Session Management (`db71c5f`)

- **Summary Objective:** Implement registration, login, logout, current-user/profile management, server-side session security, CSRF enforcement, brute-force throttling, and single-record authentication audit logs.
- **Key Deliverables:** `/api/auth/csrf/`, `/register/`, `/login/`, `/logout/`, `/me/`, `LoginRateThrottle` (`5/minute`), `UserProfileSerializer` (`full_name`-only updates), `get_client_ip` / `get_user_agent`, and frontend `AuthContext`, `ProtectedRoute`, `GuestOnlyRoute`, `LoginPage`, `RegisterPage`, and `ProfilePage`.
- **Key Decisions:** Explicitly decorated `AllowAny` DRF views (`RegisterView`, `LoginView`) with `@method_decorator(csrf_protect, name="dispatch")` and enforced `login()` + `cycle_key()` session rotation; fixed throttle-rate test binding cleanly.
- **Verification:** `15` backend tests passed (`apps.accounts` + `apps.audit`) and `npm run build` succeeded.

---

## Phase 3: Document Management and Private Storage (`10a3887`)

- **Summary Objective:** Build private document uploads, isolated owner listing, metadata inspection, backend-proxied inline preview/download, and safe deletion integrated with Supabase private Storage.
- **Key Deliverables:** `SupabaseStorageService` (`backend/apps/documents/storage.py`), strict file/MIME/magic-byte/DOCX-ZIP/UTF-8/25 MB validator + SHA-256 hashing (`validators.py`), `DocumentUploadView`, `DocumentListView`, `DocumentDetailView`, `DocumentContentView`, and frontend `MyDocumentsPage` + `DocumentPreviewModal`.
- **Key Decisions:** Ordered storage upload before DB create (cleaning up orphaned objects on DB failure) and `select_for_update()` storage deletion before DB row delete so failed storage calls keep records retryable.

---

## Phase 4: Secure Document Sharing and Immediate Revocation (`10a3887`)

- **Summary Objective:** Implement owner-controlled sharing by registered email with `VIEW` and `DOWNLOAD` roles, immediate revocation, sharing audit actions, and `Shared With Me` UI.
- **Key Deliverables:** `resolve_document_access()`, `has_revoked_share()`, `record_share_access_denied()` (`backend/apps/sharing/services.py`), `/api/documents/<uuid>/shares/`, `/api/shares/<uuid>/`, `/api/documents/shared-with-me/`, `/api/documents/<uuid>/download/`, `AuditLog.Action` migration (`0002_alter_auditlog_action.py`), `ShareDocumentModal`, and `SharedWithMePage`.
- **Key Decisions:** Blocked non-inline formats (`.docx`) on `/content/` for `VIEW`-only users (`403` + `SHARE_ACCESS_DENIED`) to prevent attachment fallback bypasses. Combined Phases 3–4 into `10a3887` (`42` tests passing).

---

## Phase 5: Security Hardening and Concurrency Verification (`b186ba1`)

- **Summary Objective:** Perform a read-only security audit, add adversarial IDOR/revocation/tamper/concurrency tests, and resolve all findings (`PHASE_5_SECURITY_AUDIT.md`, `PHASE_5_TEST_REPORT.md`).
- **Key Findings & Fixes:**
  - Multi-threaded PostgreSQL tests exposed a deadlock (`OperationalError: deadlock detected`) between `AuditLogManager.record()`'s `pg_advisory_xact_lock` and joined-table `select_for_update()` row locks. Resolved by introducing `AuditLogManager.acquire_chain_lock()` before row locks across `accounts`, `documents`, and `sharing`, plus `select_for_update(of=("self",))`.
  - Fixed fail-closed defaults on `DocumentMetadataSerializer`, added `AuditLog.verify_chain()`, and synced `SharedWithMePage` state on `403` permission downgrades.
- **Verification:** `50` PostgreSQL backend tests passed (including `3` multi-threaded `TransactionTestCase` concurrency tests), secret scan returned `0` hits, and `npm run build` passed.

---

## Frontend Redesign: Sunset Plum & Warm Cream UI (`cc3abb8`)

- **Summary Objective:** Transform the React frontend into an editorial Sunset Plum (`#1A1124`) & Warm Cream (`#F3EBE0`) SaaS experience with `Playfair Display` + `DM Sans` typography, custom SVG/CSS animations (`prefers-reduced-motion` compliant), real-API `DashboardPage`, `LandingPage`, `UploadDocumentModal`, and split-screen auth screens (`PHASE_5_FRONTEND_DESIGN_REPORT.md`).
- **Verification:** Pure CSS3/SVG implementation with zero added npm dependencies, `npm run build` (`120` modules), zero `localStorage` tokens, and zero backend changes.

---

## Initial Project Documentation (`08d9289`)

- **Summary Objective:** Create initial `README.md`, `THREATS.md`, and `PROMPTS.md` aligned with the implemented codebase through Phase 5 and the UI redesign.

---

## Production Architecture, Dockerization & Vercel/Render/Supabase Integration (`cdf6b16`, `7590c73`, `f2ba0f6`)

- **Phase 6A → 6B Architecture Adaptation (`cdf6b16`):**
  - Initial Phase 6A configuration (`PHASE_6A_PRODUCTION_READINESS_REPORT.md`) prepared a single-origin Render Docker service with multi-stage Node+Python build, `gunicorn`, `whitenoise`, `/api/health/` DB check, and shared PostgreSQL `DatabaseCache` (`trustvault_cache` migration `accounts.0002_create_cache_table`) + optional `RedisCache`.
  - Architecture was then adapted in Phase 6B (`PHASE_6B_VERCEL_RENDER_SUPABASE_REPORT.md`) to **Vercel (React frontend) + Render (backend-only Python 3.13 Docker) + Supabase (PostgreSQL via Supavisor Session Pooler IPv4 port 5432 + private Storage)**:
    - Created root [vercel.json](file:///c:/TrustVault/vercel.json) and [frontend/vercel.json](file:///c:/TrustVault/frontend/vercel.json) (both provided because Vercel scopes `vercel.json` lookup to `Root Directory = frontend`).
    - Added [ApiNoCacheMiddleware](file:///c:/TrustVault/backend/apps/accounts/middleware.py) + explicit `SESSION_COOKIE_DOMAIN = None` / `CSRF_COOKIE_DOMAIN = None`, disabled production default `CORS_ALLOWED_ORIGINS`, and added `test_vercel_proxy_session_csrf_and_no_cache_flow` (`56` backend tests passing at `cdf6b16`).
    - Converted `backend/requirements.txt` from UTF-16 LE BOM to clean UTF-8 without BOM for Linux Docker compatibility.
    - Developer manually disabled Supabase **Data API** in the Supabase Dashboard before Render deployment to prevent PostgREST exposure of Django tables in `public`, and deployed the Render backend (`https://trustvault-api-wj3u.onrender.com`).
- **Vercel–Render Connection & Trailing-Slash Fix (`7590c73`, `f2ba0f6`):**
  - `7590c73` updated the rewrite target in both Vercel configs to `https://trustvault-api-wj3u.onrender.com`.
  - Read-only live diagnostics then revealed that Express-style `"/api/:path*"` failed to match Django trailing-slash paths (e.g., `/api/health/`, `/api/auth/csrf/`) in Vercel's `path-to-regexp` matcher, returning Vercel `404 NOT_FOUND`.
  - `f2ba0f6` replaced `"/api/:path*"` with PCRE regex `"/api/(.*)"` → `"https://trustvault-api-wj3u.onrender.com/api/$1"`, restoring end-to-end `/api/*` proxying while preserving `no-store` cache headers and SPA fallback.

---

## Read-Only Final Security Audit & Vaultora Frontend Rebranding (`21a72ae`)

- **10-Phase Read-Only Security & Submission Audit:**
  - Verified live non-destructive health (`200` on Vercel-proxied & direct Render `/api/health/`), live host-only `csrftoken` cookie, live unauthenticated `403` fail-closed responses, live Origin CSRF rejection (`evil.example` → `403`) vs acceptance (`trust-vault-gilt.vercel.app`), Supabase Data API disabled (`503 PGRST002`), private `trustvault-documents` bucket (`public=False`), `0` secrets in tracked files or the live JS bundle, and flagged stale documentation plus remaining hardening improvements (CSP header, DB-level audit trigger, malware/zip-bomb checks, manual live E2E browser pass).
- **Vaultora Rebranding (`21a72ae`):**
  - Prompt Summary: Rebrand all user-facing frontend branding, navigation, pages, modals, HTML SEO metadata, and SVG favicon (`frontend/public/favicon.svg`) to **Vaultora** (*"Secure Document Access & Governance"*) while preserving the Sunset Plum & Warm Cream UI and keeping all backend, GitHub, Render, Supabase, API path, and security identifiers unchanged (`14` frontend files changed, `vite build` `✓ 120 modules transformed`).
- **Final Documentation Update (Current Task):**
  - Synchronized `README.md`, `THREATS.md`, and `PROMPTS.md` with the deployed **Vaultora** platform, Vercel + Render + Supabase architecture, `DatabaseCache` / `RedisCache` throttling, actual security limitations, and commit history through `21a72ae`.
