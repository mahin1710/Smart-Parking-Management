# PARKFLOW — API Documentation

Interactive OpenAPI / Swagger UI is served at `/docs` and ReDoc at `/redoc`.
All endpoints are prefixed with `/api/v1` (except `/health`).

## Authentication
- `POST /api/v1/auth/login` — Authenticate with email/password, returns access + refresh tokens and memberships.
- `POST /api/v1/auth/register` — Register a customer account under an organization slug.
- `POST /api/v1/auth/refresh` — Rotate refresh token (with reuse theft detection).
- `POST /api/v1/auth/logout` — Revoke refresh token.
- `POST /api/v1/auth/logout-all` — Revoke all active sessions for the current user.
- `GET /api/v1/auth/me` — Get current user profile, verification status, active role, and permissions.
- `POST /api/v1/auth/forgot-password` — Request password reset token (enumeration-safe).
- `POST /api/v1/auth/reset-password` — Reset password with token and revoke active sessions.
- `POST /api/v1/auth/resend-verification` | `POST /api/v1/auth/verify-email` — Email verification token dispatch and confirmation.
- `GET /api/v1/auth/sessions` | `DELETE /api/v1/auth/sessions/{family_id}` — List and revoke active sessions.

## Organizations & RBAC
- `GET /api/v1/organizations/plans` — List subscription plans.
- `GET /api/v1/organizations/current` | `PATCH /api/v1/organizations/current` — View/update active tenant settings.
- `GET /api/v1/organizations/users` | `POST /api/v1/organizations/users` — List/invite organization members.

## Parking Topology, Pricing & Availability
- `GET /api/v1/parking/categories` — Load slot & vehicle categories from backend.
- `GET / POST /api/v1/parking/locations` | `PATCH /api/v1/parking/locations/{id}` — Manage locations, operating hours, and availability.
- `GET /api/v1/parking/locations/{id}/floors` | `POST /api/v1/parking/floors`
- `GET /api/v1/parking/locations/{id}/zones` | `POST /api/v1/parking/zones`
- `GET /api/v1/parking/locations/{id}/slots` | `GET /api/v1/parking/locations/{id}/slots/paged` | `POST /api/v1/parking/slots` | `PATCH /api/v1/parking/slots/{id}` | `GET /api/v1/parking/slots/{id}/history`
- `GET /api/v1/parking/locations/{id}/availability` — Real-time slot availability for `[start_time, end_time)`.
- `GET / POST /api/v1/parking/pricing-policies` | `PATCH /api/v1/parking/pricing-policies/{id}` & `POST /api/v1/parking/quote`
- `GET / POST /api/v1/parking/vehicles`

## Reservations & Gate Operations
- `GET /api/v1/reservations` — Tenant-scoped reservations (customer-filtered for `CUSTOMER`).
- `POST /api/v1/reservations/hold` — Transactional `FOR UPDATE` slot hold.
- `POST /api/v1/reservations/walk-in` — Instant walk-in entry ticket.
- `POST /api/v1/reservations/{id}/cancel` — Cancel reservation & revoke active QR.
- `GET /api/v1/reservations/{id}/qr` — Retrieve QR ticket metadata.
- `POST /api/v1/reservations/gate/verify-entry` — Single-use QR entry verification.
- `POST /api/v1/reservations/gate/verify-exit` — Exit verification & overstay calculation.
- `POST /api/v1/reservations/gate/manual-open` — Audited manual barrier override.
- `GET /api/v1/reservations/gate/logs` — Gate access log feed.

## Payments & Refunds (SSLCommerz)
- `GET /api/v1/payments` — Transaction ledger.
- `POST /api/v1/payments/initiate` — Idempotent SSLCommerz payment initiation.
- `POST /api/v1/payments/sslcommerz/verify` — Server-side verification & QR issuance.
- `POST /api/v1/payments/sslcommerz/ipn` — SSLCommerz IPN webhook.
- `GET / POST /api/v1/payments/refunds` & `POST /api/v1/payments/refunds/{id}/decide`

## Hardware, Real-Time & Analytics
- `GET / POST /api/v1/hardware/devices`
- `POST /api/v1/hardware/heartbeat` | `/sensor-event` | `/gate-scan` (Authenticated via `X-Device-Code` + `X-Device-Token`).
- `WS /api/v1/ws/{organization_id}?token=<JWT>` — Real-time organization event stream.
- `GET /api/v1/analytics/dashboard` | `/revenue-export` | `/notifications` | `/audit-logs`
