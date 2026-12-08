# TrustVault — Phase 5 Security Audit Report

**Project Path:** `C:\TrustVault`  
**Scope:** Full-stack security audit of Phase 1–4 implementation (Django 6.1.4 + DRF backend, PostgreSQL, Supabase private storage, React 19 + Vite frontend), followed by targeted hardening and regression verification.

---

## 1. Existing Security Mechanisms Inspected

### 1.1 Authentication, Sessions & CSRF
- **Settings (`backend/config/settings.py`):**
  - Fail-closed DRF defaults: `SessionAuthentication` and `IsAuthenticated` globally.
  - Database-backed server-side sessions (`django.contrib.sessions.backends.db`), `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `CSRF_COOKIE_SAMESITE = "Lax"`, and environment-driven `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` (default `True` when `DEBUG=False`).
  - `DJANGO_SECRET_KEY` required via environment variable when `DEBUG=False` (`ImproperlyConfigured` otherwise).
  - Password complexity enforced via Django validators (`MinimumLengthValidator(min_length=10)`, `UserAttributeSimilarityValidator`, `CommonPasswordValidator`, `NumericPasswordValidator`).
- **Auth Views (`backend/apps/accounts/views.py`, `serializers.py`, `throttles.py`):**
  - `RegisterView`, `LoginView`, `LogoutView`, and `MeView` enforce `@method_decorator(csrf_protect, name="dispatch")`.
  - `LoginView` uses `LoginRateThrottle` (`5/minute` default), generic `401` errors (`"Invalid email or password."`), and rotates the session key (`login()` + explicit `cycle_key()` when a key already existed).
  - `RegisterSerializer` and `UserProfileSerializer` prevent privilege escalation (`is_staff`, `is_superuser`, `is_active`, `groups`, `user_permissions` cannot be set by users).

### 1.2 Document Upload, Access & Private Storage
- **Upload Validation (`backend/apps/documents/validators.py`):**
  - Denies executable/script/HTML/SVG extensions and restricts uploads to `.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`.
  - Validates both client-supplied MIME type and actual file signatures (`%PDF-`, PNG header, JPEG `FFD8FF`, DOCX ZIP structure with `[Content_Types].xml` + `word/`, and UTF-8/non-binary checks for `.txt`).
  - Enforces `MAX_UPLOAD_SIZE_BYTES` (25 MB default) before and during chunked reading while computing SHA-256.
  - Sanitizes display filenames (`sanitize_filename()`, `sanitize_header_filename()`) and generates UUID-based storage paths (`<user_uuid>/<file_uuid><ext>`).
- **Private Storage (`backend/apps/documents/storage.py`):**
  - Backend-only `SupabaseStorageService` configured from `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET`.
  - Never calls `get_public_url` or `create_signed_url`; all content delivery is proxied through Django (`DocumentContentView` and `DocumentDownloadView`) with `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0`.
  - Forces `attachment` disposition for `.docx` (and rejects `VIEW`-only inline requests for `.docx` with `403`).

### 1.3 Sharing, Authorization & Immediate Revocation
- **Live Authorization (`backend/apps/sharing/services.py`, `views.py`, `models.py`):**
  - `resolve_document_access()` queries live PostgreSQL state (`Document` + `DocumentShare(is_active=True)`) on every request without caching.
  - Non-owners without an active share receive `404` (non-disclosing); active `VIEW` recipients attempting download or non-inline `.docx` access, or recipients attempting share management or document deletion, receive `403` + `SHARE_ACCESS_DENIED` audit log.
  - `DocumentShare` enforces `unique_active_share_per_user_document` (conditional on `is_active=True`) and `prevent_self_share` at the PostgreSQL constraint level.

### 1.4 Append-Only Hash-Chained Audit Logging
- **Audit Model (`backend/apps/audit/models.py`, `admin.py`):**
  - `AuditLog.save()` blocks updates (`_state.adding` check), `AuditLog.delete()` raises `PermissionDenied`, and `AuditLogQuerySet.update()` / `.delete()` raise `PermissionDenied`.
  - `AuditLogAdmin` disables add/change/delete in Django Admin.
  - `AuditLogManager.record()` computes canonical SHA-256 `entry_hash` chained to `previous_hash` (starting from `GENESIS_HASH = "0" * 64`).
  - No application endpoint exposes `AuditLog` edit or delete operations.

### 1.5 Frontend Security Posture
- **React + Axios (`frontend/src/api/client.js`, `context/AuthContext.jsx`, `components/`, `pages/`):**
  - Verified zero occurrences of `localStorage`, `sessionStorage`, `SUPABASE`, `service_role`, or `dangerouslySetInnerHTML` in `frontend/src/`.
  - `ProtectedRoute` / `GuestOnlyRoute` enforce UI navigation boundaries; `DocumentPreviewModal` and `SharedWithMePage` hide the `Download` action when `canDownload` is `false`.

---

## 2. Vulnerabilities & Gaps Discovered During Audit

1. **PostgreSQL Lock-Ordering Deadlock Under Concurrent Revocation and Access (High — Discovered & Fixed):**
   - **Where:** `backend/apps/audit/models.py`, `backend/apps/sharing/views.py`, `backend/apps/sharing/services.py`.
   - **Root Cause:** `AuditLogManager.record()` acquired `pg_advisory_xact_lock` inside `transaction.atomic()` prior to inserting an `AuditLog` row (which takes `FOR KEY SHARE` locks on referenced `Document`/`User` rows). Meanwhile, `DocumentShareDetailView.delete()` / `.patch()` acquired `select_for_update()` across joined tables (`select_related("document", "shared_with")`) *before* calling `AuditLog.objects.record()`. Under concurrent `DELETE /api/shares/<id>/` and `GET /api/documents/<id>/download/`, PostgreSQL detected a deadlock (`OperationalError: deadlock detected` on `accounts_user` / advisory lock).
   - **Impact:** Concurrent revocation while a recipient is actively downloading could fail with a 500 `OperationalError` deadlock.

2. **Fail-Open Default in `DocumentMetadataSerializer` (Low/Medium — Discovered & Fixed):**
   - **Where:** `backend/apps/documents/serializers.py` (`get_is_owner`, `get_permission`, `get_can_download`).
   - **Root Cause:** When `context["access"]` was omitted, those methods returned `True` / `"OWNER"` / `True` by default instead of verifying ownership or failing closed. While all current callers passed owned documents or `access`, any future endpoint reusing `DocumentMetadataSerializer` without `context["access"]` would have reported owner privileges.

3. **Non-Transactional Ownership Pre-Check in `DocumentShareListCreateView.post()` (Low — Discovered & Fixed):**
   - **Where:** `backend/apps/sharing/views.py`.
   - **Root Cause:** `_require_owned_document()` ran outside `transaction.atomic()`, followed by `Document.objects.select_for_update().get(id=document.id)` inside the transaction. If the document were concurrently deleted between those two queries, `.get()` would raise `Document.DoesNotExist` (`500`) instead of `Http404`.

4. **Missing Programmatic Chain-Wide Tamper Detection Helper (Low — Improved):**
   - **Where:** `backend/apps/audit/models.py`.
   - **Finding:** Individual entries had `verify_entry_hash()`, but there was no `AuditLog.verify_chain()` helper verifying `previous_hash` continuity and `entry_hash` integrity across the entire table.

5. **Stale UI State on `403` Permission Downgrade in `SharedWithMePage` (Low — Improved):**
   - **Where:** `frontend/src/pages/SharedWithMePage.jsx`.
   - **Finding:** `404` responses refreshed `Shared With Me`, whereas `403` responses (such as when an owner downgrades `DOWNLOAD` → `VIEW` while the recipient has the page open) displayed the error without refreshing the stale Download button in the UI.

---

## 3. Changes Implemented

- **Deadlock Prevention via Strict Global Lock Ordering:**
  - Added `AuditLogManager.acquire_chain_lock()` in [audit/models.py](file:///c:/TrustVault/backend/apps/audit/models.py) and invoked it at the top of `transaction.atomic()` before any row locks in [accounts/views.py](file:///c:/TrustVault/backend/apps/accounts/views.py), [documents/views.py](file:///c:/TrustVault/backend/apps/documents/views.py), and [sharing/views.py](file:///c:/TrustVault/backend/apps/sharing/views.py).
  - Scoped `select_for_update(of=("self",))` in [sharing/services.py](file:///c:/TrustVault/backend/apps/sharing/services.py) (`resolve_document_access`) and [sharing/views.py](file:///c:/TrustVault/backend/apps/sharing/views.py) (`DocumentShareDetailView`) so row locks on `Document` or `DocumentShare` do not unnecessarily lock joined `User` or `Document` rows.
- **Fail-Closed Serializer Defaults:**
  - Updated `DocumentMetadataSerializer` in [documents/serializers.py](file:///c:/TrustVault/backend/apps/documents/serializers.py) to check `context["access"]` or `request.user.id == obj.owner_id`, failing closed (`is_owner=False`, `permission="NONE"`, `can_download=False`, `active_share_count=None`) otherwise. Passed `context={"request": request}` in [documents/views.py](file:///c:/TrustVault/backend/apps/documents/views.py).
- **Atomic Ownership Lock in Share Creation:**
  - Moved `_require_owned_document(..., lock_document=True)` inside `transaction.atomic()` in `DocumentShareListCreateView.post()` ([sharing/views.py](file:///c:/TrustVault/backend/apps/sharing/views.py)).
- **Chain-Wide Audit Integrity Verification:**
  - Added `AuditLog.verify_chain()` classmethod in [audit/models.py](file:///c:/TrustVault/backend/apps/audit/models.py) to verify every entry's `previous_hash` and SHA-256 `entry_hash` from genesis to latest.
- **Frontend Permission Sync:**
  - Updated `SharedWithMePage.jsx` ([SharedWithMePage.jsx](file:///c:/TrustVault/frontend/src/pages/SharedWithMePage.jsx)) to also refresh the shared document list when receiving `403 Forbidden`.

---

## 4. Storage URL Security Assessment

- **Bucket Privacy:** Supabase Storage is accessed solely through [documents/storage.py](file:///c:/TrustVault/backend/apps/documents/storage.py) using `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET` from backend environment variables.
- **No Public or Signed URLs:** The backend never calls `get_public_url()` or `create_signed_url()`. Every view and download request proxies bytes through Django (`DocumentContentView` / `DocumentDownloadView`) **only after** `resolve_document_access()` and permission checks pass.
- **Confirmed by Automated Test:** `test_storage_authorization_runs_before_fetch_and_no_urls_or_keys_exposed` confirms `download_bytes()` has `call_count == 0` when authorization is denied, and that API responses never include bucket names, storage paths, or Supabase URLs/keys.

---

## 5. Remaining Limitations & Manual Verification Items

1. **In-Flight External Storage Fetch Boundary:** Because `storage_service.download_bytes()` performs an external HTTP call to Supabase outside the PostgreSQL transaction lock (to avoid holding DB locks across network I/O), a download request whose authorization check completed *before* a concurrent revocation commit may still finish transferring that single response; every subsequent request is immediately blocked (`404`).
2. **Database-Level Audit Trigger Not Yet Installed:** `AuditLog` immutability is enforced at the Django ORM, `QuerySet`, `Model`, and Django Admin layers, and tampering is detectable via `AuditLog.verify_chain()`. Adding a PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `audit_auditlog` is recommended if raw SQL / superuser DB tampering must also be prevented at the database engine level.
3. **Per-Process Login Throttling Cache:** `LoginRateThrottle` uses Django's default `LocMemCache`. Multi-worker production hosting on Render should configure a shared Redis or database cache backend.
4. **Mocked Storage & Manual Browser Verification:** Automated tests replace `get_storage_service` with `FakeStorageService` so tests run offline without live Supabase credentials; live Supabase private-bucket isolation and interactive browser UI flows require manual verification (detailed in `PHASE_5_TEST_REPORT.md`).
