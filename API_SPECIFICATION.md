# PARKFLOW — API Specification

## 1. API Naming Conventions & Standards
- **Base Prefix**: All REST endpoints are prefixed with `/api/v1` (except `/health` and `/docs` / `/redoc`).
- **Resource Naming**: Plural nouns in `kebab-case` (e.g., `/parking/pricing-policies`, `/audit-logs`, `/gate/verify-entry`).
- **Action Sub-resources**: State transitions and RPC-like operations use explicit action verbs as sub-paths (`POST /reservations/hold`, `POST /reservations/{id}/cancel`, `POST /payments/refunds/{id}/decide`).
- **Authentication Headers**:
  - User endpoints: `Authorization: Bearer <access_token>` (JWT containing `sub`, `org_id`, `role`).
  - Hardware endpoints: `X-Device-Code: <device_code>` and `X-Device-Token: <secret_token>`.
  - Idempotent mutations: `Idempotency-Key: <uuid>` (required on payment initiation).
- **Pagination & Filtering**: Query parameters `page` (default `1`), `page_size` (default `20`, max `100`), plus domain filters (`location_id`, `status`, `from_date`, `to_date`).

---

## 2. Standard Request & Response Formats

### 2.1 Paginated List Response
```json
{
  "items": [
    { "id": "uuid", "..." : "..." }
  ],
  "total": 42,
  "page": 1,
  "page_size": 20
}
```

### 2.2 Standard Error Response
All `4xx` / `5xx` errors return a consistent JSON structure with a correlation request ID:
```json
{
  "error": {
    "code": "SLOT_UNAVAILABLE",
    "message": "Selected parking slot is already held or reserved for this time window.",
    "details": {
      "slot_id": "uuid",
      "conflict_start": "2026-12-06T10:00:00Z"
    },
    "request_id": "req_9f8a7b6c"
  }
}
```

### 2.3 HTTP Status Code Policy
- `200 OK` — Successful read or state transition.
- `201 Created` — Resource created (hold, location, user, walk-in).
- `400 Bad Request` / `422 Unprocessable Entity` — Validation error or invalid state transition.
- `401 Unauthorized` — Missing, expired, or invalid JWT / device token.
- `403 Forbidden` — Valid token, insufficient RBAC permission or cross-tenant/location violation.
- `404 Not Found` — Resource does not exist in caller's tenant scope.
- `409 Conflict` — Double-booking conflict, duplicate idempotency mismatch, or QR already used.
- `429 Too Many Requests` — Redis sliding-window rate limit exceeded.

---

## 3. Endpoint Catalog (`/api/v1`)

### 3.1 Authentication (`/auth`)
- `POST /auth/login` — Authenticate with email/password (Argon2id); returns access + refresh tokens and org memberships.
- `POST /auth/register` — Register a customer account under an organization slug.
- `POST /auth/refresh` — Rotate refresh token (with reuse theft detection).
- `POST /auth/logout` — Revoke refresh token family.
- `POST /auth/logout-all` — Revoke all active refresh token sessions for the current user.
- `GET /auth/me` — Get current authenticated user profile, verification status, active role, and permissions.
- `POST /auth/forgot-password` — Request a single-use password reset token (enumeration-safe).
- `POST /auth/reset-password` — Reset password using token and revoke all active sessions.
- `POST /auth/resend-verification` — Issue a single-use email verification token.
- `POST /auth/verify-email` — Verify email address using token.
- `GET /auth/sessions` | `DELETE /auth/sessions/{family_id}` — List or revoke active session families.

### 3.2 Organizations & RBAC (`/organizations`)
- `GET /organizations/plans` — List subscription plans.
- `GET /organizations/current` | `PATCH /organizations/current` — View/update active tenant settings (hold TTL, grace period, no-show window).
- `GET /organizations/users` | `POST /organizations/users` — List/invite organization members with roles and `assigned_location_ids`.

### 3.3 Parking Topology, Pricing & Availability (`/parking`)
- `GET / POST /parking/locations`
- `GET /parking/locations/{id}/floors` | `POST /parking/floors`
- `GET /parking/locations/{id}/zones` | `POST /parking/zones`
- `GET /parking/locations/{id}/slots` | `POST /parking/slots` | `PATCH /parking/slots/{id}`
- `GET /parking/locations/{id}/availability?start_time=...&end_time=...` — Real-time slot availability.
- `GET / POST /parking/pricing-policies` & `POST /parking/quote` — Calculate dynamic price quote.
- `GET / POST /parking/vehicles`

### 3.4 Reservations & Gate Operations (`/reservations`)
- `GET /reservations` — Tenant-scoped reservations (customer-filtered for `CUSTOMER`).
- `POST /reservations/hold` — Transactional `FOR UPDATE` slot hold (`HELD`).
- `POST /reservations/walk-in` — Instant walk-in entry ticket (`OCCUPIED`).
- `POST /reservations/{id}/cancel` — Cancel reservation & revoke active QR.
- `GET /reservations/{id}/qr` — Retrieve QR ticket metadata & signed payload.
- `POST /reservations/gate/verify-entry` — Single-use QR entry verification with HMAC signature check.
- `POST /reservations/gate/verify-exit` — Exit verification, overstay fee calculation, payment confirmation (`confirm_overstay_payment`), and slot release.
- `POST /reservations/gate/manual-open` — Audited manual barrier override.
- `GET /reservations/gate/logs` — Immutable gate access log feed.
- `GET /reservations/gate/dashboard` — Gate dashboard summary (recent entries, exits, invalid scans, currently parked, active reservations).

### 3.5 Payments & Refunds (`/payments`)
- `GET /payments` — Tenant-scoped transaction ledger.
- `POST /payments/initiate` — Idempotent SSLCommerz payment initiation (blocks duplicate payment on already paid reservations).
- `POST /payments/sslcommerz/verify` — Server-side validation & QR issuance.
- `POST /payments/sslcommerz/callback` — Server-side handler for `success`, `fail`, and `cancel` gateway callbacks (never trusts client redirect without `val_id` validation).
- `POST /payments/sslcommerz/ipn` — SSLCommerz server-to-server IPN webhook (`/api/v1/payments/sslcommerz/ipn`).
- `GET /payments/{id}/receipt` — Printable payment receipt.
- `POST /payments/reconcile` — Reconcile pending payments against gateway/reservation state.
- `GET /payments/finance-dashboard` — Daily/monthly revenue, transaction counts, pending refunds, location-wise revenue, and gateway breakdown.
- `GET / POST /payments/refunds` & `POST /payments/refunds/{id}/decide` — Refund request (with duplicate refund prevention) & Finance Manager approval.

#### SSLCommerz Gateway & Webhook Configuration
Set the following environment variables in `.env`:
- `SSLCOMMERZ_STORE_ID` & `SSLCOMMERZ_STORE_PASSWD` — SSLCommerz merchant credentials.
- `SSLCOMMERZ_SANDBOX=true` (uses `https://sandbox.sslcommerz.com`; `false` uses `https://securepay.sslcommerz.com`).
- `SSLCOMMERZ_MOCK_MODE=false` in live/sandbox integration; `true` for offline deterministic testing.
- `PAYMENT_CALLBACK_BASE_URL` — Publicly reachable backend base URL for IPN (`<base>/ipn`).
- `FRONTEND_BASE_URL` — Frontend URL for `success_url`, `fail_url`, and `cancel_url` redirects.

### 3.6 Hardware, Real-Time & Analytics
- `GET / POST /hardware/devices` — Device registry.
- `POST /hardware/heartbeat` | `/hardware/sensor-event` | `/hardware/gate-scan` — Device-authenticated endpoints.
- `WS /ws/{organization_id}?token=<JWT>` — Real-time organization event stream (Redis Pub/Sub fan-out, tenant & JWT verified, PII stripped).
- `GET /analytics/dashboard` — Real-time dashboard metrics (total, available, reserved, occupied, held slots, currently parked, today's reservations & revenue, entry/exit counts).
- `GET /analytics/revenue-export` | `GET /analytics/audit-logs`
- `GET /analytics/notifications` | `PATCH /analytics/notifications/{id}/read` | `POST /analytics/notifications/read-all`
- `GET / PATCH /analytics/notifications/preferences` | `POST /analytics/notifications/retry-emails`

---

## 4. Payment Lifecycle & Verification Flow

### 4.1 Payment State Machine

```mermaid
stateDiagram-v2
    [*] --> INITIATED : "POST /payments/initiate (Idempotency Key)"
    INITIATED --> PENDING : "Redirected to SSLCommerz Gateway"
    PENDING --> SUCCEEDED : "Server-Side Validation / IPN Verified"
    PENDING --> FAILED : "Gateway Declined / Amount Mismatch"
    PENDING --> CANCELLED : "Customer Cancelled at Gateway"
    SUCCEEDED --> PARTIALLY_REFUNDED : "Partial Refund Completed"
    SUCCEEDED --> REFUNDED : "Full Refund Completed"
```

### 4.2 SSLCommerz Checkout & IPN Sequence

```mermaid
sequenceDiagram
    participant User as "Customer Browser"
    participant API as "FastAPI Payment Service"
    participant DB as "PostgreSQL"
    participant SSL as "SSLCommerz Gateway"
    participant Redis as "Redis Pub/Sub"

    User->>API: "POST /payments/initiate {reservation_id, idempotency_key}"
    API->>DB: "Lock reservation (HELD -> PAYMENT_PENDING), insert payment (INITIATED)"
    API->>SSL: "Create Session API (amount, tran_id, ipn_url)"
    SSL-->>API: "GatewayPageURL + sessionkey"
    API-->>User: "200 OK {gateway_url}"
    User->>SSL: "Complete payment on hosted SSLCommerz page"
    SSL->>API: "POST /payments/sslcommerz/ipn (val_id, tran_id, amount)"
    API->>SSL: "Server-to-Server Order Validation API (val_id)"
    SSL-->>API: "VALIDATED (amount & currency match)"
    API->>DB: "Transaction: payment=SUCCEEDED, reservation=RESERVED, issue qr_ticket (ACTIVE)"
    API->>Redis: "Publish payment.succeeded & reservation.confirmed"
    API-->>User: "Redirect /payment/success -> Frontend fetches QR Ticket"
```

---

## 5. QR Entry & Exit Verification Flow

```mermaid
sequenceDiagram
    participant Gate as "Gate Operator / Scanner"
    participant API as "FastAPI Gate Service"
    participant DB as "PostgreSQL (FOR UPDATE)"
    participant Redis as "Redis Pub/Sub"

    Note over Gate,Redis: "Entry Flow (Single-Use)"
    Gate->>API: "POST /reservations/gate/verify-entry {qr_token, location_id}"
    API->>DB: "Hash token -> SELECT qr_tickets + reservations FOR UPDATE"
    alt "Valid ACTIVE ticket & RESERVED booking within window"
        API->>DB: "qr_ticket=USED_ENTRY, reservation=OCCUPIED, slot=OCCUPIED"
        API->>DB: "Insert gate_access_logs (ENTRY_GRANTED)"
        API->>Redis: "Publish gate.entry_granted"
        API-->>Gate: "200 OK {decision: ALLOW, booking_ref, slot_number}"
    else "Already USED_ENTRY / REVOKED / EXPIRED / Wrong Location"
        API->>DB: "Insert gate_access_logs (ENTRY_DENIED)"
        API-->>Gate: "409 / 403 {decision: DENY, reason}"
    end

    Note over Gate,Redis: "Exit Flow (Overstay Check)"
    Gate->>API: "POST /reservations/gate/verify-exit {qr_token, location_id}"
    API->>DB: "SELECT qr_tickets + reservations FOR UPDATE"
    API->>API: "Check now > end_time + grace_period -> Compute overstay_amount"
    alt "No unpaid overstay (or overstay settled)"
        API->>DB: "qr_ticket=USED_EXIT, reservation=COMPLETED, slot=VACANT"
        API->>DB: "Insert gate_access_logs (EXIT_GRANTED)"
        API->>Redis: "Publish gate.exit_granted"
        API-->>Gate: "200 OK {decision: ALLOW, overstay_amount: 0}"
    else "Unpaid overstay balance"
        API-->>Gate: "200 OK {decision: PAYMENT_REQUIRED, overstay_amount}"
    end
```
