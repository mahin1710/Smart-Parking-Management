# PARKFLOW — Security Plan

## 1. Authentication & Session Security
- **Password Hashing**: Argon2id (`argon2-cffi`) with strong memory/time cost parameters. Plaintext passwords are never logged or persisted.
- **Access Tokens**: Short-lived JWTs (default 15 minutes) signed with HS256/RS256 (`SECRET_KEY` from environment). Includes `sub` (user ID), `jti`, `org_id`, `role`, and `exp`.
- **Refresh Tokens**: Cryptographically random 64-byte tokens stored as SHA-256 hashes in `refresh_tokens` with a `family_id`. Every refresh rotates the token; reuse of a rotated/revoked token immediately revokes the entire token family (theft detection).
- **CSRF Protection**: For any cookie-based refresh/session flow, `SameSite=Lax` + double-submit CSRF token validation (`X-CSRF-Token`) is enforced on state-changing requests.

## 2. Multi-Tenant Isolation & RBAC
- Every tenant-owned table has a non-null `organization_id` foreign key.
- Repository methods require `organization_id` as an explicit parameter; no unscoped `.all()` queries are exposed to tenant endpoints.
- `require_permissions(...)` dependency checks both `membership.role` permissions and `location_ids` scope for `LOCATION_MANAGER`, `GATE_OPERATOR`, and `SECURITY_STAFF`.
- Cross-tenant access attempts return `403 Forbidden` (or `404 Not Found` to avoid resource existence leakage) and are recorded in `audit_logs`.

## 3. QR Ticket Security & Replay Protection
- QR tokens are generated with `secrets.token_urlsafe(32)` + HMAC-SHA256 signature.
- Only the SHA-256 hash (`token_hash`) is persisted in `qr_tickets`; the raw token is returned only to the authorized ticket owner.
- QR payloads contain no PII (no name, email, phone, or card data).
- Entry verification checks inside a database `FOR UPDATE` transaction:
  1. Token exists, matches `organization_id` and `location_id`.
  2. Ticket status is `ACTIVE` (not `USED_ENTRY`, `USED_EXIT`, `REVOKED`, or `EXPIRED`).
  3. Current time is within `[valid_from, valid_until]`.
  4. Reservation status is `RESERVED`.
- Upon entry, ticket transitions atomically to `USED_ENTRY`, preventing any replay or duplicate entry.

## 4. Payment Security (SSLCommerz)
- Zero cardholder data (PAN, CVV, expiry) ever touches PARKFLOW servers.
- Every payment initiation requires an `idempotency_key`.
- Client-side redirects (`/payment/success`) are informational only and never mutate payment or reservation state.
- Payment confirmation occurs exclusively via server-side SSLCommerz Validation API / IPN signature & amount/currency verification.

## 5. API, Transport & Infrastructure Hardening
- **Rate Limiting**: Redis-backed sliding-window rate limiter on `/auth/*`, `/payments/*`, and `/hardware/*` endpoints.
- **Input Validation**: Strict Pydantic v2 schemas with length bounds, regexes, and enum constraints.
- **SQL Injection Prevention**: Parameterized SQLAlchemy 2 ORM queries exclusively; zero raw string-interpolated SQL.
- **CORS & Security Headers**: Explicit `ALLOWED_ORIGINS` list; Nginx & FastAPI middleware inject `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Strict-Transport-Security` (when TLS enabled).
- **Hardware Device Auth**: Devices authenticate with `X-Device-Code` and `X-Device-Token` (verified against Argon2/SHA-256 `secret_hash`).
- **Audit Logging**: All login failures, role changes, manual gate overrides, QR revocations, refunds, and cross-tenant admin actions are logged immutably in `audit_logs`.
