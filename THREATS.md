# Vaultora — Security Threat Model

**Product:** Vaultora (*"Secure Document Access & Governance"*)

**Repository / Path:** `Jyothsna-190506/TrustVault` (`C:\TrustVault`)

**Source of Truth:** Implemented and deployed codebase as of commit `21a72ae` (React 19 + Vite on Vercel, Django 6.1.4 + DRF + Gunicorn on Render, Supabase PostgreSQL via Supavisor Session Pooler, Supabase private Storage bucket `trustvault-documents`).

---

## A. System Overview & Trust Boundaries

```text
[ Untrusted Browser / Client ]
        │  HTTPS + Host-only Cookies (sessionid, csrftoken) + X-CSRFToken
        ▼  Trust Boundary 1: Browser <-> Vaultora React SPA (UI is NOT a security boundary)
[ Vercel Edge Proxy (https://trust-vault-gilt.vercel.app) ]
        │  /api/(.*) rewrite -> Render (Cache-Control: no-store; forwards Cookie, Origin, CSRF headers)
        ▼  Trust Boundary 2: Vercel Edge Proxy <-> Render Django + DRF Backend
[ Render Container (Gunicorn + Django + DRF + ApiNoCacheMiddleware + WhiteNoise) ]
        ├──► Trust Boundary 3: Render <-> Supabase PostgreSQL (Session Pooler IPv4 Port 5432, sslmode=require, Data API disabled)
        └──► Trust Boundary 4: Render <-> Supabase Private Storage (trustvault-documents, backend-only service_role key)
```

1. **Browser ↔ React SPA:** Completely untrusted execution environment. Route guards (`ProtectedRoute`) and conditional buttons (`canDownload`) exist strictly for UX—all enforcement happens on Django.
2. **Vercel Edge Proxy ↔ Render Backend:** Rewriting `/api/(.*)` makes browser requests same-origin on Vercel (`withCredentials: true`), preserving host-only `SameSite=Lax` cookies while Django validates `Origin` against explicit `CSRF_TRUSTED_ORIGINS`.
3. **Render ↔ Supabase PostgreSQL:** Connects over TLS (`DB_SSL_REQUIRE=True`) via Supavisor Session Pooler (`5432`), enabling advisory locks (`pg_advisory_xact_lock`), `select_for_update`, prepared statements (`psycopg`), and shared `DatabaseCache`. Supabase Data API (`rest/v1/`) is disabled (`503`).
4. **Render ↔ Supabase Private Storage:** Only the Render backend holds `SUPABASE_SERVICE_ROLE_KEY`. Clients never communicate with Supabase directly or receive storage URLs.

---

## B. Threat Scenarios, Controls, and Residual Risks

For each threat below: **(1)** Threat scenario, **(2)** Potential impact, **(3)** Existing mitigation (verified in code/tests/live config), and **(4)** Remaining limitations or residual risk.

### 1. Unauthorized Access
1. **Threat scenario:** An unauthenticated client or unrelated registered user requests protected endpoints (`/api/auth/me/`, `/api/documents/`, `/api/documents/<uuid>/`, `/content/`, `/download/`).
2. **Potential impact:** Exposure of private user account details, document metadata, or confidential file contents.
3. **Existing mitigation:** DRF enforces fail-closed `IsAuthenticated` globally (`backend/config/settings.py`). `DocumentListView` restricts results to `owner=request.user`; `SharedWithMeListView` restricts to active shares (`shared_with=request.user, is_active=True`). `resolve_document_access()` (`backend/apps/sharing/services.py`) verifies ownership or active share on every request. Live production `GET /api/auth/me/` and `GET /api/documents/` unauthenticated return `403`.
4. **Remaining limitations / residual risk:** Account compromise (stolen password) exposes data accessible to that account until logout or credential reset.

### 2. Broken Access Control and IDOR
1. **Threat scenario:** An authenticated user guesses or substitutes another user's `Document` UUID or `DocumentShare` UUID into `/api/documents/<uuid>/`, `/content/`, `/download/`, `/shares/`, or `/api/shares/<uuid>/`.
2. **Potential impact:** Cross-account document retrieval, unauthorized permission grants/changes, or deletion of victims' documents.
3. **Existing mitigation:** `User`, `Document`, and `DocumentShare` use UUIDv4 primary keys. `resolve_document_access()`, `_require_owned_document()`, and `_get_owner_share()` validate caller ownership or active recipient grant on the server, returning indistinguishable `404 Not Found` for outsiders and revoked recipients so object existence is not disclosed. Verified by `Phase5SecurityHardeningTests.test_idor_and_non_disclosing_responses_across_all_endpoints`.
4. **Remaining limitations / residual risk:** Active recipients legitimately know the shared document UUID and receive `403` (rather than `404`) when attempting owner-only mutations (`DELETE`, share management), which is intentional.

### 3. Session Theft and Session Security
1. **Threat scenario:** XSS reads auth tokens from `localStorage`, attackers perform pre-login session fixation, MITM captures cookies over HTTP, CDN caches user responses, or logged-out cookies remain usable.
2. **Potential impact:** Full session hijacking and account takeover.
3. **Existing mitigation:** Database-backed sessions (`SESSION_ENGINE = "django.contrib.sessions.backends.db"`), `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Lax"`, `SESSION_COOKIE_SECURE = True`, `SESSION_COOKIE_DOMAIN = None` (host-only for Vercel origin), `HSTS` (`31536000`), zero tokens in `localStorage`/`sessionStorage`, `cycle_key()` on login, `logout()` session flush on signout, and `Cache-Control: private, no-store...` enforced by both Vercel and `ApiNoCacheMiddleware`. Verified in `AuthSecurityTests` and `test_vercel_proxy_session_csrf_and_no_cache_flow`.
4. **Remaining limitations / residual risk:** Automated tests do not yet explicitly verify expired `SESSION_COOKIE_AGE` (`86400s`) rejection or mid-session behavior if an account's `is_active` is flipped to `False`; periodic `manage.py clearsessions` is not scheduled automatically.

### 4. Cross-Site Request Forgery (CSRF)
1. **Threat scenario:** A third-party origin tricks a logged-in user's browser into submitting `POST`, `PATCH`, or `DELETE` calls (login CSRF, document upload, sharing, permission escalation, revocation, deletion) through Vercel's same-origin proxy.
2. **Potential impact:** State-changing actions executed without user consent.
3. **Existing mitigation:** All state-changing views (including `AllowAny` `RegisterView` and `LoginView`) enforce `@method_decorator(csrf_protect, name="dispatch")` and/or DRF `SessionAuthentication`. Production sets `CSRF_COOKIE_DOMAIN = None`, `CSRF_COOKIE_SAMESITE = "Lax"`, `CSRF_COOKIE_SECURE = True`, `CORS_ALLOWED_ORIGINS = []`, and exact `CSRF_TRUSTED_ORIGINS` (`https://trust-vault-gilt.vercel.app`, never wildcards like `https://*.vercel.app`). Verified live (`https://evil.example` rejected `403`; Vercel origin passed CSRF check).
4. **Remaining limitations / residual risk:** Pre-auth `@csrf_protect` failures return Django's generic HTML `403` template (no traceback/secrets) rather than JSON; preview branch deployments on separate `*.vercel.app` hostnames are intentionally blocked unless explicitly listed.

### 5. Brute-Force Login Attempts
1. **Threat scenario:** Automated credential guessing or stuffing against `POST /api/auth/login/`.
2. **Potential impact:** Compromise of accounts with weak or reused passwords.
3. **Existing mitigation:** `LoginRateThrottle` (`AnonRateThrottle`, scope `"login"`, `5/minute`) paired with 4 Django password validators (`min_length=10`) and identical generic `401` responses on unknown email vs. wrong password. In `backend/config/settings.py`, `CACHES` uses `RedisCache` when `REDIS_URL` is configured and automatically uses shared PostgreSQL `DatabaseCache` (`trustvault_cache`, migration `accounts.0002_create_cache_table`) when `DEBUG=False` (`LocMemCache` is used **only** when `DEBUG=True`). Verified by `test_database_cache_shared_login_throttling_works`.
4. **Remaining limitations / residual risk:** `AnonRateThrottle` tracks per-IP client keys (`X-Forwarded-For` behind proxies) rather than per-account exponential lockout, so distributed IPs or shared NATs have asymmetric behavior; `trustvault_cache` table cleanup relies on Django cache culling rather than Redis TTL eviction unless `REDIS_URL` is added.

### 6. Unauthorized Document Downloads
1. **Threat scenario:** A `VIEW`-only recipient invokes `/api/documents/<uuid>/download/`, supplies `?download=true` or `?disposition=attachment` to `/content/`, or requests `/content/` for a `.docx` file expecting attachment fallback.
2. **Potential impact:** Unauthorized download/exfiltration of view-restricted files.
3. **Existing mitigation:** `_serve_document_content()` (`backend/apps/documents/views.py`) enforces `access.can_download` on `DocumentDownloadView`, `download`/`disposition` query flags, and non-inline formats (`INLINE_SAFE_MIME_TYPES` excludes `.docx`), returning `403 Forbidden` + recording `SHARE_ACCESS_DENIED`. Verified by `DocumentSharingSecurityTests`.
4. **Remaining limitations / residual risk:** Viewing an inline file inherently transfers the rendered content to the viewer's browser, so screen capture or browser memory inspection cannot be prevented. **Downloaded files saved by an authorized `DOWNLOAD` recipient cannot be recalled.**

### 7. Permission Escalation
1. **Threat scenario:** Users inject `is_staff`/`is_superuser` during registration or profile `PATCH`, or recipients call `PATCH /api/shares/<uuid>/` / `DELETE /api/documents/<uuid>/` to elevate privileges or delete owner files.
2. **Potential impact:** Admin takeover, self-promotion to `DOWNLOAD`, or destructive owner actions by recipients.
3. **Existing mitigation:** `RegisterSerializer` and `UserProfileSerializer` allowlist safe fields (`full_name`); `DocumentShareDetailView._get_owner_share()` and `DocumentDetailView.delete()` enforce owner-only authorization and log `SHARE_ACCESS_DENIED`; `DocumentMetadataSerializer` fails closed (`is_owner=False`, `permission="NONE"`) without context. Verified across `AuthSecurityTests` and `Phase5SecurityHardeningTests`.
4. **Remaining limitations / residual risk:** Superuser accounts must be provisioned out-of-band via Django CLI/Admin with strong credentials.

### 8. Revoked Access
1. **Threat scenario:** After an owner revokes a share, a recipient retries cached browser tabs, known `/content/` or `/download/` URLs, logs out and back in, or races revocation against concurrent requests.
2. **Potential impact:** Stale permissions allowing post-revocation access.
3. **Existing mitigation:** Revocation atomically updates `is_active=False`, `revoked_at`, and `revoked_by` on `DocumentShare`. All document/share endpoints query live PostgreSQL state (no permission cache). Concurrent transaction handling acquires `AuditLog.objects.acquire_chain_lock()` before row locks (`select_for_update(of=("self",))`) to avoid deadlocks. Verified by `test_revocation_blocks_known_urls_and_survives_logout_relogin` and multi-threaded PostgreSQL tests.
4. **Remaining limitations / residual risk:** A single HTTP response whose authorization check completed before a concurrent revocation commit may finish streaming its already-fetched bytes; all subsequent requests fail immediately (`404`). Previously downloaded local copies cannot be recalled.

### 9. Malicious or Oversized Uploads
1. **Threat scenario:** Attackers upload executables (`.exe`, `.sh`, `.svg`, `.html`, `.js`), spoofed MIME types, binary blobs renamed `.txt`, path-traversal filenames (`../../evil.pdf`), or oversized/zip-bomb payloads.
2. **Potential impact:** Stored XSS (via `.svg`/`.html`), header injection, storage exhaustion, or malware distribution.
3. **Existing mitigation:** `validate_and_hash_upload()` (`backend/apps/documents/validators.py`) enforces executable denylist, allowlist (`.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`), MIME matching, magic-byte/DOCX-ZIP/UTF-8 content verification, chunked `MAX_UPLOAD_SIZE_BYTES` (25 MB) enforcement, path traversal stripping (`sanitize_filename`), unpredictable UUID storage paths, `X-Content-Type-Options: nosniff`, and RFC 5987 sanitized `Content-Disposition`.
4. **Remaining limitations / residual risk:** **No antivirus, malware, or Content Disarm & Reconstruction (CDR) scanning** is implemented (e.g., macros/JavaScript inside structurally valid PDFs or DOCX files are not scanned). `.docx` validation reads `namelist()` without bounding total uncompressed entry size (zip-bomb decompression bound not enforced), and validated files up to 25 MB are buffered in worker RAM before upload.

### 10. Storage Exposure
1. **Threat scenario:** Attackers enumerate bucket object paths, obtain public/signed storage URLs bypassing Django, or access corrupted objects.
2. **Potential impact:** Direct unauthenticated downloads or post-revocation storage bypass.
3. **Existing mitigation:** Supabase bucket `trustvault-documents` is confirmed `public=False`; `SupabaseStorageService` uses backend-only `SUPABASE_SERVICE_ROLE_KEY` and never calls `get_public_url()` or `create_signed_url()`. `DocumentMetadataSerializer` and `SharedWithMeItemSerializer` omit `storage_bucket`, `storage_path`, and URLs. Authorization executes before `download_bytes()` (`test_storage_authorization_runs_before_fetch_and_no_urls_or_keys_exposed`).
4. **Remaining limitations / residual risk:** `_serve_document_content()` does not re-verify the SHA-256 digest of bytes returned from Supabase against `document.sha256_hash` at download time; trust relies on Supabase bucket isolation and keeping `SUPABASE_SERVICE_ROLE_KEY` strictly server-side.

### 11. Audit-Log Tampering
1. **Threat scenario:** Malicious insiders or compromised admin accounts alter or delete rows in `audit_auditlog` via ORM, Admin UI, or SQL to hide unauthorized actions.
2. **Potential impact:** Loss of forensic integrity and non-repudiation.
3. **Existing mitigation:** No public API exists to alter `AuditLog`. `AuditLog.save()` blocks updates, `AuditLog.delete()` and `AuditLogQuerySet.update()/delete()` raise `PermissionDenied`, and `AuditLogAdmin` disables add/change/delete. `AuditLog.objects.record()` serializes concurrent writes using `pg_advisory_xact_lock` + SHA-256 hash chaining (`previous_hash` → `entry_hash`), and `AuditLog.verify_chain()` detects tampering (`test_audit_chain_detects_sql_tampering_and_admin_blocks_edits`).
4. **Remaining limitations / residual risk:** **There is no PostgreSQL `BEFORE UPDATE OR DELETE` trigger** blocking row mutation at the database engine layer itself; anyone holding direct SQL superuser credentials can mutate rows (though `verify_chain()` detects the break post-facto). No automated periodic `verify_chain()` alert or end-user Audit Explorer UI exists yet.

### 12. Database Compromise
1. **Threat scenario:** Interception of Render → Supabase DB traffic, or unintended exposure of Django tables through Supabase's PostgREST Data API (`anon`/`authenticated` roles) in the `public` schema.
2. **Potential impact:** Exposure of password hashes, session records, metadata, sharing grants, and audit trails.
3. **Existing mitigation:** `DATABASE_URL` connects via Supavisor Session Pooler with `DB_SSL_REQUIRE=True` (`sslmode=require`), PBKDF2 password hashing protects stored passwords, and Supabase **Data API** was manually disabled in the Supabase Dashboard (verified live: `GET /rest/v1/` returns `503 PGRST002`).
4. **Remaining limitations / residual risk:** If Supabase Data API were ever re-enabled in the dashboard without explicit PostgreSQL schema hardening (`REVOKE ALL ON SCHEMA public / ALL TABLES ... FROM anon, authenticated` or RLS enabled without policies), Django tables in `public` would become queryable via PostgREST.

### 13. Secret Leakage
1. **Threat scenario:** Exposing `DJANGO_SECRET_KEY`, `DATABASE_URL`, or `SUPABASE_SERVICE_ROLE_KEY` in Git commits, `.env` files, error responses, audit metadata, or the Vercel JS bundle.
2. **Potential impact:** Complete bypass of session signing, database confidentiality, and private storage isolation.
3. **Existing mitigation:** Secrets live strictly in Render Dashboard / gitignored local `.env`; [Dockerfile](file:///c:/TrustVault/Dockerfile) uses a transient non-persisted `build-only-collectstatic-placeholder` only during `collectstatic`; `settings.py` fails closed with `ImproperlyConfigured` if `DJANGO_SECRET_KEY` is missing when `DEBUG=False`. Tracked Git files and the live Vercel JS bundle (`389,753` bytes) scanned with `0` leaked credentials.
4. **Remaining limitations / residual risk:** Operational discipline is required when managing Render/Supabase dashboard credentials and rotating keys if ever exposed locally.

### 14. Deployment and Infrastructure Risks
1. **Threat scenario:** Cross-site cookie rejection between Vercel and Render domains, CDN caching of authenticated API responses, multi-instance migration races, missing browser security policies, or IP spoofing behind layered proxies.
2. **Potential impact:** Broken auth, cross-user CDN cache leakage, deployment errors, or weakened XSS defense-in-depth.
3. **Existing mitigation:** Vercel `/api/(.*)` rewrite keeps cookies same-origin/host-only; both Vercel and Django (`ApiNoCacheMiddleware`) send `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0`; Django enables HSTS, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and `SECURE_PROXY_SSL_HEADER`.
4. **Remaining limitations / residual risk:**
   - **No `Content-Security-Policy` (CSP) header** is currently configured on Vercel or Django.
   - `get_client_ip()` reads the leftmost `HTTP_X_FORWARDED_FOR` entry without validating trusted proxy hop counts (client-supplied header prefixes could affect logged audit IPs behind Vercel → Cloudflare → Render).
   - Startup `python manage.py migrate --noinput` in [Dockerfile](file:///c:/TrustVault/Dockerfile) suits single-instance Free tier deploys; scaling beyond 1 instance requires moving `migrate` to Render's paid `preDeployCommand`.
   - Render Free inactivity spin-down and Supabase Free 7-day inactivity pause / 500 MB database limit can cause temporary `503` availability delays during cold wakes.

---

## C. Implemented Controls vs. Recommended Future Improvements

| Security Area | Implemented Now | Recommended Future Improvement |
|---|---|---|
| **Audit Immutability** | ORM/Model/QuerySet/Admin blocks + SHA-256 `verify_chain()` + advisory lock | PostgreSQL `BEFORE UPDATE OR DELETE` trigger on `audit_auditlog` + Audit Explorer API/UI |
| **Brute-Force Defense** | `LoginRateThrottle` (`5/minute`) via `RedisCache` / `DatabaseCache` (`trustvault_cache`) | Provision `REDIS_URL` + add per-account exponential backoff |
| **Upload Hardening** | Extension, MIME, magic bytes, DOCX structure, UTF-8 text, 25 MB chunked limit | Async malware / CDR scanning + `.docx` uncompressed zip-bomb bounds + download SHA-256 re-check |
| **Supabase DB Defense** | `sslmode=require` via Session Pooler + Data API disabled in Dashboard | Explicit SQL `REVOKE ALL` from `anon`/`authenticated` + RLS defense-in-depth |
| **Web & Proxy Hardening** | Vercel `/api/(.*)` proxy, host-only cookies, `no-store`, HSTS, `DENY`, `nosniff` | Add strict `Content-Security-Policy`, JSON `CSRF_FAILURE_VIEW`, and trusted proxy hop check in `get_client_ip()` |
