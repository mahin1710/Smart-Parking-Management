# PARKFLOW — Security & Multi-Tenant Authorization Plan

## 1. Multi-Tenant Authorization Strategy
PARKFLOW enforces **Defense-in-Depth** across three layers so that no tenant can ever read or mutate another tenant's data:

1. **Identity & Tenant Binding (JWT)**:
   - Every access token embeds `sub` (user ID), `org_id` (active organization UUID), `role` (membership role), `jti`, and `exp` (15 min).
   - `get_current_user` and `get_current_tenant` dependencies verify that the user is active, the organization is `ACTIVE`/`TRIAL` (not `SUSPENDED`), and the `organization_memberships` record is active.
   - `PLATFORM_SUPER_ADMIN` cross-tenant actions require explicit platform-admin routes and are recorded in `audit_logs`.
2. **Granular RBAC + Location Scoping**:
   - `require_permissions(...)` maps the caller's role to a strict permission set (e.g., `reservations:write`, `refunds:approve`, `gates:operate`, `hardware:manage`).
   - Location-scoped roles (`LOCATION_MANAGER`, `GATE_OPERATOR`, `SECURITY_STAFF`) are additionally restricted to their `assigned_location_ids` list; any request targeting an unassigned `location_id` fails with `403 Forbidden`.
   - `CUSTOMER` role queries are automatically filtered to `customer_id == current_user.id`.
3. **Repository / Query-Layer Scoping**:
   - Every tenant-owned table has a non-null `organization_id` foreign key.
   - All service and repository queries explicitly include `.where(Model.organization_id == org_id)`. No unscoped `.all()` queries are exposed to tenant endpoints.
   - Cross-tenant resource lookups return `404 Not Found` (or `403 Forbidden` when org mismatch is explicit) to prevent resource ID enumeration.

---

## 2. Authentication & Session Security
- **Password Hashing**: Argon2id (`argon2-cffi`) with strong memory/time cost parameters. Plaintext passwords are never logged or persisted.
- **Access Tokens**: Short-lived JWTs (default 15 minutes) signed with HS256/RS256 (`SECRET_KEY` from environment).
- **Refresh Tokens**: Cryptographically random 64-byte tokens stored as SHA-256 hashes in `refresh_tokens` with a `family_id`. Every refresh rotates the token; reuse of a rotated/revoked token immediately revokes the entire token family (theft detection).
- **CSRF Protection**: For any cookie-based refresh/session flow, `SameSite=Lax` + double-submit CSRF token validation (`X-CSRF-Token`) is enforced on state-changing requests.

---

## 3. QR Ticket Security & Replay Protection
- QR tokens are generated with `secrets.token_urlsafe(32)` + HMAC-SHA256 signature.
- Only the SHA-256 hash (`token_hash`) is persisted in `qr_tickets`; the raw token is returned only to the authorized ticket owner.
- QR payloads contain **zero PII** (no name, email, phone, or card data).
- Entry verification checks inside an atomic PostgreSQL `SELECT ... FOR UPDATE` transaction:
  1. Token exists and matches `organization_id` and `location_id`.
  2. Ticket status is `ACTIVE` (not `USED_ENTRY`, `USED_EXIT`, `REVOKED`, or `EXPIRED`).
  3. Current UTC time is within `[valid_from, valid_until]`.
  4. Reservation status is `RESERVED`.
- Upon entry, the ticket transitions atomically to `USED_ENTRY`, preventing any replay or duplicate entry.

---

## 4. Payment Security (SSLCommerz)
- Zero cardholder data (PAN, CVV, expiry) ever touches PARKFLOW servers.
- Every payment initiation requires an `idempotency_key` (unique per payment attempt) to prevent double-charging on retries.
- Client-side redirects (`/payment/success`) are informational only and never mutate payment or reservation state.
- Payment confirmation occurs exclusively via server-side SSLCommerz Validation API / IPN signature, transaction ID, currency, and amount verification.

---

## 5. API, Transport & Hardware Hardening
- **Rate Limiting**: Redis-backed sliding-window rate limiter on `/auth/*`, `/payments/*`, and `/hardware/*` endpoints.
- **Input Validation**: Strict Pydantic v2 schemas with length bounds, regexes, and enum constraints.
- **SQL Injection Prevention**: Parameterized SQLAlchemy 2 ORM queries exclusively; zero raw string-interpolated SQL.
- **CORS & Security Headers**: Explicit `ALLOWED_ORIGINS` list; Nginx & FastAPI middleware inject `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Strict-Transport-Security` (when TLS is enabled).
- **Hardware Device Auth**: Devices authenticate with `X-Device-Code` and `X-Device-Token` (verified against hashed `secret_hash`).
- **Audit Logging**: All login failures, role changes, manual gate overrides, QR revocations, refunds, and cross-tenant admin actions are logged immutably in `audit_logs`.
