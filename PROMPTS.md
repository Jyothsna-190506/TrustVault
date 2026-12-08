# TrustVault — AI Development and Engineering Log

**Project Path:** `C:\TrustVault`  
**Development Model:** Phased, developer-gated AI-assisted engineering with explicit review, automated PostgreSQL test verification, and manual approval before every Git commit.

> **Transparency Note:** The phase entries below are **prompt summaries** derived from the actual development session instructions and repository commit history (`19a5cac` through `cc3abb8`). They are intentionally written as structured engineering summaries rather than verbatim transcripts, and no prompt wording has been fabricated. Every phase's AI-generated code was reviewed, tested against PostgreSQL/Vite, and approved by the developer prior to committing.

---

## Phase 1: Project Foundation (`19a5cac`)

- **Prompt Summary (Session Instruction):** Initialize the TrustVault full-stack workspace with React + Vite + React Router + Axios + Plain CSS3 on the frontend and Python + Django + DRF + PostgreSQL on the backend, including environment variable templates and initial database models, without implementing the full application prematurely.
- **Objective:** Establish a clean, modular, security-first foundation ready for iterative development.
- **Main Engineering Tasks:**
  - Created `backend/` Python 3.13 virtual environment (`Django==6.1.4`, `djangorestframework==3.18.3`, `psycopg[binary]==3.3.9`, `dj-database-url`, `python-dotenv`, `django-cors-headers`, `supabase`).
  - Created modular Django apps under `backend/apps/`: `accounts`, `documents`, `sharing`, and `audit`.
  - Designed initial models: `accounts.User` (UUID PK, email login), `documents.Document` (private bucket + path metadata, SHA-256 hash), `sharing.DocumentShare` (`VIEW`/`DOWNLOAD`, `is_active`, conditional `UniqueConstraint` + `CheckConstraint`), and `audit.AuditLog` (append-only ORM guards + SHA-256 hash chaining).
  - Scaffolded `frontend/` (`React 19.3.1`, `Vite 6.4.6`, `react-router-dom`, `axios`) with Vite `/api` proxy and Axios CSRF/credential defaults.
- **Important Constraints & Security Requirements:**
  - Use PostgreSQL (no SQLite in production), no hardcoded credentials, fail-closed DRF defaults (`SessionAuthentication` + `IsAuthenticated`), server-side DB sessions, and wait for developer approval after checks.
- **Debugging & Architectural Decisions:**
  - `manage.py makemigrations` initially hung when no local PostgreSQL server was running on `localhost:5432`. Added `DB_CONNECT_TIMEOUT` (default `5s`) in `backend/config/settings.py` so offline consistency checks fail fast while preserving strict PostgreSQL support.
  - Developer subsequently configured `backend/.env` with a generated `DJANGO_SECRET_KEY` and PostgreSQL connection, and verified `manage.py migrate` and `manage.py showmigrations` against live PostgreSQL.
- **Testing & Verification:** `manage.py check` (0 issues), `manage.py makemigrations` (`0001_initial` for all 4 apps), `npm run build` (`vite build` succeeded).

---

## Phase 2: Secure Authentication and Session Management (`db71c5f`)

- **Prompt Summary (Session Instruction):** Build user registration, login, logout, current-user/profile endpoints, session and CSRF hardening, single-record audit logging for auth events, frontend auth pages/state, and comprehensive automated tests.
- **Objective:** Deliver password-hashed, CSRF-enforced, session-rotated authentication with zero browser token storage.
- **Main Engineering Tasks:**
  - Implemented `GET /api/auth/csrf/`, `POST /api/auth/register/`, `POST /api/auth/login/`, `POST /api/auth/logout/`, `GET /api/auth/me/`, and `PATCH /api/auth/me/` in `backend/apps/accounts/`.
  - Added `LoginRateThrottle` (`5/minute`), `UserProfileSerializer` (restricting mutable fields to `full_name`), and `apps/audit/utils.py` (validated IP & user-agent extraction).
  - Built `AuthContext`, `ProtectedRoute`, `GuestOnlyRoute`, `Navbar`, `LoginPage`, `RegisterPage`, and `ProfilePage` in `frontend/src/`.
- **Important Constraints & Security Requirements:**
  - Never allow privilege escalation (`is_staff`, `is_superuser`), never return session IDs or use `localStorage`, enforce CSRF even on unauthenticated `POST` endpoints, rotate session keys on login, and record exactly one audit log per auth event without secrets in metadata.
- **Debugging & Architectural Decisions:**
  - Wrapped `AllowAny` DRF views (`RegisterView`, `LoginView`) with `@method_decorator(csrf_protect, name="dispatch")` because DRF's `APIView.as_view()` exempts Django's CSRF middleware unless authenticated.
  - Fixed a test failure in `test_login_throttling_blocks_excessive_attempts` caused by DRF's `SimpleRateThrottle` binding `THROTTLE_RATES` at import time; tested the live configured `5/minute` threshold and cleared cache between tests.
- **Testing & Verification:** `manage.py check` (0 issues), `manage.py makemigrations --check --dry-run` (no changes), `manage.py test -v 2` (**15 tests passed** across `apps.accounts` and `apps.audit`), `npm run build` (succeeded). Developer verified local server startup (`runserver`) and approved commit.

---

## Phase 3: Secure Document Management and Private Storage *(combined in `10a3887`)*

- **Prompt Summary (Session Instruction):** Integrate private Supabase Storage via a dedicated backend service module, implement validated document upload, isolated listing/metadata, backend-proxied inline viewing/downloading, safe deletion, frontend My Documents UI, and automated tests with mocked storage.
- **Objective:** Ensure uploaded files remain strictly private, validated against spoofing/traversal, and consistent between PostgreSQL and Supabase Storage.
- **Main Engineering Tasks:**
  - Built `SupabaseStorageService` in `backend/apps/documents/storage.py` (never exposing public or signed URLs).
  - Built `backend/apps/documents/validators.py` validating extension, MIME type, magic-byte/DOCX-ZIP/UTF-8 signatures, chunked 25 MB size limits, SHA-256 hashing, and filename sanitization.
  - Implemented `POST /api/documents/upload/`, `GET /api/documents/`, `GET/DELETE /api/documents/<uuid>/`, and `GET /api/documents/<uuid>/content/` with `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store...`.
  - Built `MyDocumentsPage.jsx`, `DocumentPreviewModal.jsx`, and `frontend/src/api/documents.js` with drag-and-drop upload, real progress bar, preview modal, and delete confirmation.
- **Debugging & Architectural Decisions:**
  - Handled storage-before-DB ordering on upload (with cleanup on DB failure) and `select_for_update()` storage-before-DB ordering on delete so failed storage deletions leave DB state retryable.
  - Fixed a multipart test failure when raw `\r\n` in a test filename interfered with Django's multipart parser; added direct unit assertions on `sanitize_filename` and `sanitize_header_filename` alongside full upload/header checks.
- **Testing & Verification:** `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py test -v 2` (**32 tests passed** with mocked storage), `npm run build` (succeeded). Developer ran local Django and Vite dev servers to configure `.env` and test interactively.

---

## Phase 4: Secure Document Sharing and Immediate Revocation (`10a3887`)

- **Prompt Summary (Session Instruction):** Reuse the `DocumentShare` model to implement owner-only sharing by registered email with `VIEW` and `DOWNLOAD` permissions, live server-side authorization on every request, immediate revocation, sharing audit actions, `Shared With Me` UI, and security regression tests.
- **Objective:** Guarantee granular recipient permissions and immediate revocation without deleting the underlying document or relying on frontend checks.
- **Main Engineering Tasks:**
  - Extended `AuditLog.Action` (`0002_alter_auditlog_action.py`) with `DOCUMENT_SHARED`, `DOCUMENT_SHARE_REVOKED`, `DOCUMENT_SHARE_PERMISSION_CHANGED`, `SHARED_DOCUMENT_VIEWED`, `SHARED_DOCUMENT_DOWNLOADED`, and `SHARE_ACCESS_DENIED`.
  - Created `backend/apps/sharing/services.py` (`resolve_document_access`, `has_revoked_share`, `record_share_access_denied`), `serializers.py`, `views.py`, and `urls.py`.
  - Implemented `/api/documents/<uuid>/shares/`, `/api/shares/<uuid>/`, `/api/documents/shared-with-me/`, and `/api/documents/<uuid>/download/`.
  - Built `ShareDocumentModal.jsx`, `SharedWithMePage.jsx`, and updated `DocumentPreviewModal.jsx` and `MyDocumentsPage.jsx`.
- **Debugging & Architectural Decisions:**
  - Prevented a `VIEW`-permission bypass on non-inline files (`.docx`): `/content/` returns `403 Forbidden` instead of falling back to an attachment download when the caller lacks `DOWNLOAD` permission.
  - Because Phase 3 had not yet been committed separately, Phase 3 and Phase 4 changes were committed together in `10a3887` with developer approval (verified via a read-only Git inspection afterward).
- **Testing & Verification:** `manage.py check`, `manage.py makemigrations --check --dry-run`, `manage.py test -v 2` (**42 tests passed**), `npm run build` (succeeded).

---

## Phase 5: Security Hardening and Immediate Revocation Verification (`b186ba1`)

- **Prompt Summary (Session Instruction):** Perform a read-only security audit of Phases 1–4 first, verify immediate revocation, all 6 permission transitions, IDOR resistance, storage URL isolation, multi-threaded concurrent access, and audit immutability/tamper detection, fix any verified issues, and produce `PHASE_5_SECURITY_AUDIT.md` and `PHASE_5_TEST_REPORT.md`.
- **Objective:** Validate TrustVault's authorization and concurrency behavior under adversarial and race-condition tests.
- **Main Engineering Tasks & Debugging Discoveries:**
  - Read-only audit inspected all backend and frontend source modules.
  - Added `backend/apps/sharing/tests_phase5_security.py` (5 `APITestCase` security tests + 3 multi-threaded PostgreSQL `TransactionTestCase` concurrency tests).
  - **Critical Discovery:** `test_concurrent_revocation_and_access_leaves_no_stale_state` uncovered a real PostgreSQL deadlock (`OperationalError: deadlock detected`) caused by lock-ordering inversion between `pg_advisory_xact_lock` inside `AuditLogManager.record()` and `select_for_update()` across joined tables in `DocumentShareDetailView`.
  - **Fixes Implemented:** Added `AuditLogManager.acquire_chain_lock()` to enforce global lock ordering (`acquire_chain_lock()` before row locks across `accounts`, `documents`, and `sharing`), scoped `select_for_update(of=("self",))`, fixed fail-closed defaults in `DocumentMetadataSerializer`, locked document inside `transaction.atomic()` during share creation, added `AuditLog.verify_chain()`, and synced `SharedWithMePage` on `403` permission downgrades.
- **Testing & Verification:** `manage.py check` (0 issues), `manage.py makemigrations --check --dry-run` (no changes), `manage.py test -v 2` (**50 tests passed**, including all 3 PostgreSQL concurrency tests), frontend static secret scan (0 matches), `npm run build` (succeeded). Produced [PHASE_5_SECURITY_AUDIT.md](file:///c:/TrustVault/PHASE_5_SECURITY_AUDIT.md) and [PHASE_5_TEST_REPORT.md](file:///c:/TrustVault/PHASE_5_TEST_REPORT.md).

---

## Frontend Redesign: Sunset Plum & Warm Cream UI (`cc3abb8`)

- **Prompt Summary (Session Instruction):** Redesign the TrustVault frontend using a Sunset Plum (`#1A1124`) and Warm Cream (`#F3EBE0`) editorial palette with `Playfair Display` + `DM Sans` typography, custom vault/transfer/lock/scroll animations, a landing page, real-data dashboard, enhanced document library, and split-screen auth/profile screens—without modifying any backend code or using mock data.
- **Objective:** Deliver a cohesive, commercial-grade SaaS UI while preserving all security boundaries and React/Axios integrations.
- **Main Engineering Tasks:**
  - Implemented pure CSS3 + SVG animations (`AnimatedVaultIllustration`, floating cards, animated sunset gradient, `SecureTransferDiagram`, upload vault-entry animation, `SecurityLockBanner`, `ScrollReveal`) with `@media (prefers-reduced-motion: reduce)` support and zero added npm dependencies.
  - Created `LandingPage.jsx`, `DashboardPage.jsx` (100% real API stats), and `UploadDocumentModal.jsx`; redesigned `Navbar.jsx`, `MyDocumentsPage.jsx`, `SharedWithMePage.jsx`, `ShareDocumentModal.jsx`, `LoginPage.jsx`, `RegisterPage.jsx`, and `ProfilePage.jsx`.
- **Testing & Verification:** `npm run build` (`✓ 120 modules transformed. ✓ built in 9.22s`), static scan confirming 0 `localStorage` tokens or exposed secrets, and `git status` confirming 0 backend files altered. Automated headless Chrome inspection could not connect (`DevToolsActivePort` not enabled on host Chrome), so interactive browser verification was documented as manual testing in [PHASE_5_FRONTEND_DESIGN_REPORT.md](file:///c:/TrustVault/PHASE_5_FRONTEND_DESIGN_REPORT.md).

---

## Documentation & Future Phases (Current / Planned)

- **Documentation (Current):** Authored root `THREATS.md`, `PROMPTS.md`, and `README.md` strictly aligned with the verified implementation.
- **Not Yet Implemented / Planned:**
  - User-facing Owner/Admin Audit Log Explorer API and React page (audit logs are currently recorded in PostgreSQL and viewable read-only in Django Admin).
  - Production Render deployment (`gunicorn`, `whitenoise`, production `.env` values, and PostgreSQL trigger hardening on `audit_auditlog`).
