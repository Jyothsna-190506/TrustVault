# TrustVault — Security Threat Model

**Project Path:** `C:\TrustVault`  
**Source of Truth:** Implemented codebase as of commit `cc3abb8` (Django 6.1.4 + DRF backend, PostgreSQL, Supabase private Storage, React 19 + Vite frontend).

---

## A. System Overview

TrustVault is a secure document-sharing web application designed around server-side authorization and backend-mediated private file delivery:

- **React Frontend (`frontend/`):** React 19 + Vite SPA using React Router and Axios (`withCredentials: true`). Holds only the authenticated user profile in React state and a CSRF token in module memory—no JWTs, session IDs, or Supabase keys are stored in the browser.
- **Django REST Framework Backend (`backend/`):** Modular Django 6.1.4 application (`apps.accounts`, `apps.documents`, `apps.sharing`, `apps.audit`) with fail-closed DRF defaults (`SessionAuthentication`, `IsAuthenticated`).
- **PostgreSQL Database:** Stores user accounts, server-side sessions (`django_session`), document metadata (`documents_document`), sharing permissions (`sharing_documentshare`), and append-only hash-chained audit logs (`audit_auditlog`).
- **Supabase Private Storage (`backend/apps/documents/storage.py`):** Stores encrypted-at-rest binary objects inside a private bucket accessed solely by the backend using `SUPABASE_SERVICE_ROLE_KEY`. Public URLs and signed URLs are never generated or returned to clients; Django proxies all inline views and downloads after live authorization checks.
- **Authentication & Sessions (`backend/apps/accounts/`):** Custom email-authenticated `User` model with UUID primary keys, PBKDF2 password hashing, database-backed `HttpOnly` sessions, session key rotation on login, and CSRF enforcement on state-changing routes.

---

## B. Assets to Protect

| Asset | Sensitivity | Where Stored / Handled |
|---|---|---|
| **User Credentials** | Critical | PBKDF2 hashes in `accounts_user.password`; never stored in plaintext or logged. |
| **Authentication Sessions** | Critical | Server-side rows in `django_session`; cookie `sessionid` (`HttpOnly`, `SameSite=Lax`). |
| **Uploaded Documents** | High | Private Supabase Storage bucket under `<owner_uuid>/<file_uuid>.<ext>`. |
| **Document Metadata** | Medium–High | `documents_document` (`id`, `title`, `original_filename`, `mime_type`, `file_size`, `sha256_hash`). |
| **Sharing Permissions** | High | `sharing_documentshare` (`VIEW` / `DOWNLOAD`, `is_active`, `revoked_at`, `revoked_by`). |
| **Audit Logs** | High (Integrity) | `audit_auditlog` (append-only, SHA-256 hash-chained trail of security events). |
| **Supabase & App Secrets** | Critical | `backend/.env` / host environment (`SUPABASE_SERVICE_ROLE_KEY`, `DJANGO_SECRET_KEY`, `DATABASE_URL`). |

---

## C. Trust Boundaries

```text
[ Untrusted Browser / Client ]
        │  HTTPS / Cookie (sessionid + csrftoken) + X-CSRFToken
        ▼  Trust Boundary 1: Browser <-> React SPA (UI is NOT a security boundary)
[ React + Vite Frontend ]
        │  Axios JSON / Multipart requests (withCredentials: true)
        ▼  Trust Boundary 2: Frontend <-> Django REST Framework API
[ Django + DRF Backend ]  (Authentication, CSRF, Input Validation, Authorization)
        ├──► Trust Boundary 3: Backend <-> PostgreSQL (TLS / psycopg, transactions & locks)
        └──► Trust Boundary 4: Backend <-> Supabase Storage (Private bucket + Service Role key)
```

1. **Browser ↔ React Frontend:** Completely untrusted execution environment. Users or attackers can inspect DevTools, modify React state, forge Axios calls, or call `/api/*` directly with `curl`. Frontend permission hiding (`canDownload`, `ProtectedRoute`) is strictly UX, never authorization.
2. **Frontend ↔ Django Backend:** Primary application security boundary. Enforces CSRF (`CsrfViewMiddleware` / `csrf_protect`), server-side session authentication, login throttling, upload validation, and live DB authorization before any data or storage access occurs.
3. **Backend ↔ PostgreSQL:** Connects over `psycopg` (TLS configurable via `DB_SSL_REQUIRE` / `DATABASE_URL`). Critical multi-step operations use `transaction.atomic()`, `select_for_update(of=("self",))`, and PostgreSQL advisory locks (`pg_advisory_xact_lock`) for hash-chain serialization.
4. **Backend ↔ Supabase Storage:** Only the Django backend possesses `SUPABASE_SERVICE_ROLE_KEY` and `SUPABASE_STORAGE_BUCKET`. Clients never communicate directly with Supabase Storage.

---

## D. Threat Actors

- **Unauthenticated Attackers:** Internet users without valid session cookies attempting enumeration, credential stuffing, CSRF, or direct document URL access.
- **Malicious Registered Users:** Authenticated users with valid sessions probing other users' document UUIDs, share IDs, or attempting privilege escalation.
- **Unauthorized / Revoked Recipients:** Users who previously received a `VIEW` or `DOWNLOAD` share (or currently hold `VIEW`-only) attempting to download, delete, re-share, or retain access after revocation.
- **Compromised User Accounts:** Attackers who steal a user's password or intercept a session outside TLS.
- **Database / Storage Access Attackers:** Attackers attempting to tamper with historical audit records or reach the storage bucket directly bypassing the Django API.

---

## E. Threat Scenarios and Mitigations

### 1. Unauthorized Document Access
1. **Threat description:** An unauthenticated client or unrelated authenticated user requests `/api/documents/`, `/api/documents/<uuid>/`, `/api/documents/<uuid>/content/`, or `/api/documents/<uuid>/download/`.
2. **Potential impact:** Confidentiality breach exposing private user files or confirming document existence.
3. **Implemented mitigation:** Global DRF `IsAuthenticated` rejects unauthenticated requests (`403`). `DocumentListView` filters `owner=request.user`; `DocumentDetailView`, `DocumentContentView`, and `DocumentDownloadView` call `resolve_document_access(request.user, document_id)` in `backend/apps/sharing/services.py`, raising `Http404` when the caller is neither owner nor active recipient.
4. **Evidence / Test:** `DocumentSecurityTests.test_listing_isolation_pagination_and_metadata_access`, `test_unauthorized_and_unauthenticated_content_access_rejected`; `DocumentSharingSecurityTests.test_isolation_recipient_cannot_delete_and_owner_retains_full_access`.
5. **Residual risk:** If an owner's own account is compromised, the attacker inherits owner access until password change/session invalidation.

### 2. IDOR (Insecure Direct Object Reference) Attacks
1. **Threat description:** An attacker substitutes document UUIDs or share UUIDs belonging to another user into API paths or payloads (e.g., `/api/documents/<other_uuid>/`, `/api/shares/<other_share_id>/`).
2. **Potential impact:** Cross-account data disclosure, unauthorized permission tampering, or deletion of another user's files.
3. **Implemented mitigation:** Non-sequential UUIDv4 primary keys on `User`, `Document`, and `DocumentShare`, paired with mandatory server-side ownership/active-share checks (`resolve_document_access`, `_require_owned_document`, `_get_owner_share`) returning indistinguishable `404 Not Found` responses for inaccessible resources (preventing existence leaks).
4. **Evidence / Test:** `Phase5SecurityHardeningTests.test_idor_and_non_disclosing_responses_across_all_endpoints` (tests existing UUIDs vs. random UUIDs across metadata, content, download, delete, share creation, and share modification).
5. **Residual risk:** Active recipients who legitimately know a document exists receive `403` (rather than `404`) when attempting owner-only operations on that shared document, which is intentional per API design.

### 3. Privilege Escalation
1. **Threat description:** A user supplies `is_staff=True`, `is_superuser=True`, `is_active`, or `email` during registration (`POST /api/auth/register/`), profile updates (`PATCH /api/auth/me/`), or tries to escalate a `VIEW` share to `DOWNLOAD` (`PATCH /api/shares/<id>/`).
2. **Potential impact:** Unauthorized admin/staff access or self-granted download/owner rights.
3. **Implemented mitigation:** `RegisterSerializer` accepts only `full_name`, `email`, `password`, `password_confirm` and calls `User.objects.create_user()`. `UserProfileSerializer` restricts updates to `full_name` (`read_only_fields = ("id", "email", "is_staff", "created_at", "updated_at")`). `DocumentShareDetailView._get_owner_share()` denies recipients attempting `PATCH`/`DELETE` on shares (`403` + `SHARE_ACCESS_DENIED`). `DocumentMetadataSerializer` fails closed (`is_owner=False`, `permission="NONE"`) without context.
4. **Evidence / Test:** `AuthSecurityTests.test_registration_prevents_privilege_escalation`, `test_profile_update_only_updates_full_name_and_blocks_privilege_escalation`; `DocumentSharingSecurityTests.test_non_owner_cannot_revoke_or_modify_share`; `Phase5SecurityHardeningTests.test_storage_authorization_runs_before_fetch_and_no_urls_or_keys_exposed`.
5. **Residual risk:** Superuser accounts must still be provisioned carefully via CLI (`createsuperuser`) with strong credentials.

### 4. Session Attacks (Fixation, Hijacking, Stale Sessions)
1. **Threat description:** An attacker attempts session fixation using a pre-login session key, reads session tokens from `localStorage` via XSS, or reuses a logged-out session cookie.
2. **Potential impact:** Account takeover via stolen or fixed session identifiers.
3. **Implemented mitigation:** Database-backed server-side sessions (`SESSION_ENGINE = "django.contrib.sessions.backends.db"`), `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, and `SESSION_COOKIE_SECURE = True` when `DEBUG=False`. `LoginView` calls Django `login()` plus explicit `cycle_key()` if a prior key existed, deleting old session rows. `LogoutView` calls `logout()`, flushing the DB session. Frontend stores zero tokens in `localStorage`/`sessionStorage`.
4. **Evidence / Test:** `AuthSecurityTests.test_successful_login_creates_server_session_and_secure_cookie_settings`, `test_session_rotates_after_login_and_deletes_prior_session`, `test_logout_destroys_session_and_blocks_protected_endpoints`.
5. **Residual risk:** In local dev with `DJANGO_DEBUG=True` over HTTP, `SESSION_COOKIE_SECURE` defaults to `False`; HTTPS and `SESSION_COOKIE_SECURE=True` are mandatory in production.

### 5. Cross-Site Request Forgery (CSRF)
1. **Threat description:** A malicious third-party website tricks a user's browser into submitting `POST`, `PATCH`, or `DELETE` requests (login, registration, upload, share, revoke, delete) using ambient cookies.
2. **Potential impact:** Unauthorized document uploads, sharing grants, revocations, deletions, or login CSRF.
3. **Implemented mitigation:** All state-changing views—including `AllowAny` `RegisterView` and `LoginView`—are decorated with `@method_decorator(csrf_protect, name="dispatch")`, paired with `CsrfViewMiddleware`, DRF `SessionAuthentication`, `SameSite=Lax`, and `CSRF_TRUSTED_ORIGINS` from env variables.
4. **Evidence / Test:** `AuthSecurityTests.test_csrf_enforced_on_register_login_logout_and_profile_patch`; `DocumentSecurityTests.test_unauthenticated_and_csrf_missing_uploads_rejected`, `test_owner_can_delete_document_and_audit_preserves_hash_chain`.
5. **Residual risk:** If frontend and backend are deployed on separate `.onrender.com` hostnames (considered cross-site by browsers), `SameSite=Lax` blocks cross-site `POST` cookies unless served under a shared site/reverse proxy or explicitly reconfigured.

### 6. Brute-Force Login Attempts
1. **Threat description:** Automated password guessing against `POST /api/auth/login/`.
2. **Potential impact:** Compromise of accounts with weak or reused passwords.
3. **Implemented mitigation:** `LoginRateThrottle` (`AnonRateThrottle`, scope `"login"`, default `5/minute` configurable via `LOGIN_THROTTLE_RATE`), Django password validators (`min_length=10`, common/numeric/similarity checks), and identical generic `401 {"detail": "Invalid email or password."}` responses preventing account enumeration. Failed logins are logged (`LOGIN_FAILED`).
4. **Evidence / Test:** `AuthSecurityTests.test_login_throttling_blocks_excessive_attempts`, `test_incorrect_password_and_unknown_email_return_identical_generic_error`, `test_weak_password_and_mismatch_rejected`.
5. **Residual risk:** `LoginRateThrottle` currently relies on Django's default per-process `LocMemCache` and IP-based keys (`AnonRateThrottle`). Distributed botnets or multi-worker deployments can bypass per-process limits unless backed by Redis/DB cache and account-level lockouts (**recommended future improvement**).

### 7. File and MIME Spoofing
1. **Threat description:** An attacker uploads an executable (`.exe`, `.sh`, `.html`, `.svg`), renames malware to `.pdf`/`.docx`/`.txt`, or spoofs the `Content-Type` header.
2. **Potential impact:** Malware distribution, stored XSS via SVG/HTML, or content-type confusion attacks.
3. **Implemented mitigation:** `validate_and_hash_upload()` in `backend/apps/documents/validators.py` enforces an executable denylist, strict extension allowlist (`.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`), extension-to-MIME matching, chunked `MAX_UPLOAD_SIZE_BYTES` enforcement (defeating size-header spoofing), and content verification (`%PDF-`, PNG/JPEG magic headers, DOCX ZIP `[Content_Types].xml` + `word/` check, UTF-8 non-binary checks for `.txt`). Content responses include `X-Content-Type-Options: nosniff` and force `attachment` for `.docx`.
4. **Evidence / Test:** `DocumentSecurityTests.test_unsupported_and_executable_extensions_rejected`, `test_mime_spoofing_and_signature_mismatches_rejected`, `test_oversized_file_rejected`, `test_docx_forces_attachment_disposition`.
5. **Residual risk:** Deep polyglot/macro payload inspection (e.g., malicious PDF JavaScript or DOCX macros inside valid structures) is not performed; antivirus/CDR scanning is a recommended future improvement.

### 8. Path Traversal
1. **Threat description:** An attacker supplies filenames like `../../etc/passwd.txt` or header-injection characters (`\r`, `\n`, `"`, `;`) during upload.
2. **Potential impact:** Arbitrary file writes on storage/filesystem or HTTP `Content-Disposition` header injection.
3. **Implemented mitigation:** `sanitize_filename()` strips both `/` and `\` directory segments and control/special characters. Storage object keys never use the user-supplied filename (`f"{request.user.id}/{uuid.uuid4()}{ext}"`). Download responses sanitize `Content-Disposition` via `sanitize_header_filename()` + RFC 5987 percent-encoding.
4. **Evidence / Test:** `DocumentSecurityTests.test_path_traversal_filename_sanitized_and_storage_path_unpredictable`, `test_owner_can_view_and_download_with_secure_headers_and_audit_logs`.
5. **Residual risk:** Negligible for storage paths; display titles are sanitized/escaped by React when rendered.

### 9. Storage URL Leakage
1. **Threat description:** Public bucket URLs, signed URLs, bucket names, or `storage_path` values leak in API responses, allowing recipients to bypass backend authorization or keep accessing files after revocation.
2. **Potential impact:** Permanent unauthenticated or post-revocation access to private documents.
3. **Implemented mitigation:** `SupabaseStorageService` uses a private bucket and never calls `get_public_url()` or `create_signed_url()`. `DocumentMetadataSerializer` and `SharedWithMeItemSerializer` omit `storage_bucket`, `storage_path`, and URLs. All file bytes proxy through Django after `resolve_document_access()`, with `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0`.
4. **Evidence / Test:** `Phase5SecurityHardeningTests.test_storage_authorization_runs_before_fetch_and_no_urls_or_keys_exposed` (verifies `download_bytes` `call_count == 0` when denied and zero bucket/path/URL leakage).
5. **Residual risk:** A file **already downloaded** by an authorized `DOWNLOAD` recipient before revocation cannot be recalled from that recipient's local device. (Likewise, if signed URLs were ever introduced in the future, they would remain valid until expiration unless the provider supports token revocation.)

### 10. Permission Bypass (`VIEW` vs. `DOWNLOAD`)
1. **Threat description:** A `VIEW`-only recipient calls `/api/documents/<uuid>/download/`, passes `?download=true` or `?disposition=attachment` to `/content/`, or requests `/content/` on a non-inline `.docx` file to trigger a fallback attachment download.
2. **Potential impact:** Unauthorized local file exfiltration by view-only recipients.
3. **Implemented mitigation:** Both `DocumentDownloadView` (`force_download=True`) and `DocumentContentView` enforce `access.can_download` in `_serve_document_content()`, returning `403 Forbidden` + recording `SHARE_ACCESS_DENIED` whenever a `VIEW`-only user requests download, attachment disposition, or a non-inline-safe format like `.docx`.
4. **Evidence / Test:** `DocumentSharingSecurityTests.test_view_permission_allows_metadata_and_inline_view_but_denies_download`, `test_view_only_recipient_cannot_bypass_via_non_inline_docx_content_endpoint`.
5. **Residual risk:** A recipient viewing an inline document in their browser necessarily receives the rendered bytes to display in-browser (e.g., screenshots or browser-level capture remain an inherent client-side property of viewing).

### 11. Revocation Races & Stale Access
1. **Threat description:** After an owner revokes a share (`DELETE /api/shares/<id>/`), the recipient retries previously opened URLs, document UUIDs, or logs out and logs back in expecting cached permissions.
2. **Potential impact:** Continued access by a revoked user.
3. **Implemented mitigation:** Revocation atomically sets `is_active=False`, `revoked_at`, and `revoked_by` on `DocumentShare`. Every metadata, view, download, and listing call queries PostgreSQL `is_active=True` live—zero permission caching. Post-revocation requests return `404` and log `SHARE_ACCESS_DENIED`.
4. **Evidence / Test:** `DocumentSharingSecurityTests.test_immediate_revocation_blocks_all_recipient_endpoints_and_preserves_document`; `Phase5SecurityHardeningTests.test_revocation_blocks_known_urls_and_survives_logout_relogin`, `test_all_permission_state_transitions_enforced_immediately`.
5. **Residual risk:** An HTTP content download whose authorization query completed *prior* to a concurrent revocation commit may finish streaming that single in-flight response while Django retrieves bytes from Supabase; every subsequent request fails immediately (`404`).

### 12. Concurrent Access & Race Conditions
1. **Threat description:** Simultaneous share creation creates duplicate active shares; concurrent `AuditLog` writes fork the hash chain; concurrent revocation and download cause PostgreSQL row-lock deadlocks.
2. **Potential impact:** Integrity errors, duplicate shares, broken audit hash chain, or HTTP 500 `OperationalError` deadlocks.
3. **Implemented mitigation:** PostgreSQL conditional constraint `unique_active_share_per_user_document`, `transaction.atomic()` with `select_for_update(of=("self",))`, and strict global lock ordering (`AuditLog.objects.acquire_chain_lock()` via `pg_advisory_xact_lock` acquired before row locks).
4. **Evidence / Test:** `ConcurrentSharingTransactionTests.test_concurrent_duplicate_share_requests_and_audit_chain_remain_consistent`, `test_concurrent_audit_logging_maintains_unbroken_hash_chain`, `test_concurrent_revocation_and_access_leaves_no_stale_state`.
5. **Residual risk:** Multi-process concurrency across multiple Gunicorn workers should be re-verified under load testing in production.

### 13. Audit Log Tampering
1. **Threat description:** An attacker or malicious insider attempts to alter or delete `AuditLog` entries via APIs, Django ORM, Django Admin, or raw SQL to erase tracks.
2. **Potential impact:** Loss of forensic non-repudiation.
3. **Implemented mitigation:** No API endpoint permits reading/editing/deleting `AuditLog` records. `AuditLog.save()` rejects updates, `AuditLog.delete()` raises `PermissionDenied`, `AuditLogQuerySet.update()` / `.delete()` raise `PermissionDenied`, and `AuditLogAdmin` disables add/change/delete. `AuditLog.verify_chain()` verifies hash-chain continuity (`previous_hash` and SHA-256 `entry_hash`) across all rows.
4. **Evidence / Test:** `AuditLogImmutabilityTests.test_audit_log_is_append_only_and_hash_chained`; `Phase5SecurityHardeningTests.test_audit_chain_detects_sql_tampering_and_admin_blocks_edits`.
5. **Residual risk:** Direct PostgreSQL superuser SQL (`UPDATE`/`DELETE`) can still mutate rows at the database layer (though `AuditLog.verify_chain()` detects it). Adding a PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `audit_auditlog` is a **recommended future improvement** to block mutations inside the DB engine itself.

### 14. Credential Exposure
1. **Threat description:** Leaking `DJANGO_SECRET_KEY`, `DATABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, passwords, or session IDs in source code, Git, API errors, audit metadata, or frontend bundles.
2. **Potential impact:** Full database, session, or storage bucket compromise.
3. **Implemented mitigation:** All secrets are loaded from environment variables (`backend/.env`, gitignored in `.gitignore`). `settings.py` raises `ImproperlyConfigured` if `DJANGO_SECRET_KEY` is missing with `DJANGO_DEBUG=False`. Storage errors map to generic messages (`503`/`502`). Static scan across `frontend/src/` confirmed 0 secret/token exposures. `AuditLog` tests assert passwords/secrets are absent from `metadata`.
4. **Evidence / Test:** `AuthSecurityTests.test_audit_logs_recorded_once_with_valid_hash_chain_and_no_secrets`; `DocumentSecurityTests.test_missing_storage_config_fails_safely`; `Phase5SecurityHardeningTests.test_storage_authorization_runs_before_fetch_and_no_urls_or_keys_exposed`.
5. **Residual risk:** Operational security depends on keeping `.env` files out of version control and rotating keys if ever exposed locally.

---

## F. Summary: Implemented vs. Recommended Future Improvements

| Category | Implemented Now | Recommended Future Improvement |
|---|---|---|
| **Audit Immutability** | ORM/Model/QuerySet/Admin blocks + `AuditLog.verify_chain()` | PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `audit_auditlog` |
| **Audit Visibility** | Logged in PostgreSQL + read-only Django Admin | Owner/Admin Audit Log Explorer API & React page (next phase) |
| **Brute-Force Throttling** | DRF `LoginRateThrottle` (`5/minute`) via `LocMemCache` | Shared Redis cache + per-account exponential backoff |
| **Upload Inspection** | Extension, MIME, magic-bytes, DOCX ZIP, UTF-8, size checks | Asynchronous antivirus / Content Disarm & Reconstruction (CDR) |
| **Deployment Hardening** | Env-driven `SECURE_*` headers, `SSL`, `HttpOnly`, `SameSite=Lax` | Reverse proxy / same-site domain routing on Render + `gunicorn` |
