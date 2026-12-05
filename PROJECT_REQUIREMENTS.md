# PARKFLOW — Project Requirements Specification

## 1. Executive Summary
**PARKFLOW** is a commercial-grade, multi-tenant Smart Parking Management SaaS platform designed for real-world parking operators, shopping malls, hospitals, airports, office complexes, and commercial parking businesses. It provides end-to-end operational control—from tenant onboarding and dynamic pricing to real-time slot occupancy, reservation holds, cryptographic QR ticketing, SSLCommerz payment processing, gate operator workflows, and extensible IoT/hardware integration.

---

## 2. Multi-Tenant Architecture & Isolation
- Every tenant-owned entity carries a mandatory `organization_id` foreign key.
- Strict tenant isolation is enforced at the FastAPI dependency, service, and SQLAlchemy repository/query layers.
- Cross-tenant access is denied by default and permitted only for explicitly authorized `PLATFORM_SUPER_ADMIN` operations (with full audit logging).
- Organizations manage their own:
  - Administrators & employees
  - Subscription plan & usage limits
  - Parking locations, floors, zones, and slots
  - Customers, vehicles, and reservations
  - Pricing policies, payments, refunds, and financial reports
  - Hardware devices and gate access logs

---

## 3. User Roles & RBAC Matrix

| Role | Scope | Key Responsibilities & Permissions |
| :--- | :--- | :--- |
| **Platform Super Admin** | Platform-wide | Manage organizations, subscription plans, global system settings, platform audit logs, cross-tenant support. |
| **Parking Business Owner** | Organization | Full control over organization settings, billing/subscription, locations, staff, pricing, and financial analytics. |
| **Organization Admin** | Organization | Manage locations, floors, zones, slots, staff (except owner), pricing policies, hardware devices, and reports. |
| **Location Manager** | Assigned Location(s) | Manage floors, zones, slots, local pricing overrides, walk-ins, reservations, and gate operators at assigned locations. |
| **Finance Manager** | Organization | View transactions, revenue reports, settlements, and process/approve refunds. |
| **Gate Operator** | Assigned Location(s) | Operate gate dashboard, verify QR entry/exit, handle walk-in vehicles, manual barrier overrides (audited). |
| **Security Staff** | Assigned Location(s) | Monitor live occupancy, inspect gate access logs, flag incidents, verify vehicle/QR validity. |
| **Customer** | Self / Public | Search locations & availability, manage vehicles, create/hold/pay reservations, view QR tickets, request cancellations/refunds. |

Every protected backend endpoint enforces:
1. Valid JWT access token (or API key/device token for hardware).
2. Active user & active organization membership.
3. Granular permission check (e.g., `reservations:write`, `refunds:approve`, `gates:operate`).

---

## 4. Functional Modules

1. **Authentication & Authorization**: Email/password login (Argon2id), JWT short-lived access tokens, refresh-token rotation & revocation (Redis + DB), RBAC permissions, CSRF protection for cookie flows, rate limiting.
2. **Organization & Subscription Management**: Tenant onboarding, plan tiers (Starter, Growth, Enterprise), location/slot/device quotas, feature flags.
3. **Location, Floor, Zone & Slot Management**: Geo-located parking facilities (Leaflet map coordinates), multi-floor hierarchy, logical zones, slot categories (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`).
4. **Vehicle & Customer Management**: Customer profiles, license plate registration, vehicle types, frequent parker history.
5. **Availability & Reservation Engine**: Real-time availability search, configurable temporary slot holds (`HELD`) with automatic Celery/Redis expiration, double-booking prevention via PostgreSQL `SELECT ... FOR UPDATE` + exclusion/partial unique constraints.
6. **Dynamic Pricing Engine**: Base hourly rates, slot-category multipliers, peak-hour / weekend rules, minimum/maximum daily caps, grace periods, overstay fee calculation.
7. **QR Ticket & Gate Verification**: Cryptographically random opaque tokens (`secrets.token_urlsafe`), HMAC-signed verification payload, single-use entry, controlled exit with overstay settlement, revocation, replay prevention, and immutable `gate_access_logs`.
8. **Payment & Refund System**: Gateway abstraction layer with **SSLCommerz** (Bangladesh) as the primary adapter. Server-side validation API, IPN/webhook signature & amount verification, idempotency keys, refund workflow & status tracking.
9. **Walk-in Parking Management**: Instant ticket issuance at entry gate without prior online reservation, occupancy tracking, exit fee calculation & cash/digital settlement.
10. **Gate Operator Dashboard**: Dedicated high-contrast operational view for QR scan/manual entry, barrier control, walk-in issuance, and live gate feed.
11. **Hardware & IoT Integration**: Device registry (`QR_SCANNER`, `BARRIER_GATE`, `PARKING_SENSOR`, `IOT_GATEWAY`, `MQTT_BRIDGE`), device token auth, heartbeat monitoring, command dispatch, and an interactive Python hardware simulator.
12. **Real-Time Events (WebSockets + Redis Pub/Sub)**: Live occupancy updates, reservation state changes, gate entry/exit alerts, payment confirmations, and live KPI updates.
13. **Notifications**: In-app & event-driven notifications (reservation confirmed, hold expiring, payment receipt, overstay alert).
14. **Reports & Analytics**: Revenue by location/gateway, occupancy rate trends, peak hours, average duration, refund summaries, CSV export.
15. **Audit Logs & System Settings**: Immutable audit trail for security-sensitive actions, per-organization settings (hold TTL, grace period, currency, timezone).

---

## 5. Booking Lifecycle State Machine
```
AVAILABLE ──(hold)──► HELD ──(checkout)──► PAYMENT_PENDING ──(payment verified)──► RESERVED
                       │                         │                                    │
                  (hold expires)           (payment fails)                       (QR entry)
                       ▼                         ▼                                    ▼
                    EXPIRED                  CANCELLED                             OCCUPIED
                                                                                      │
                                                                                 (QR exit)
                                                                                      ▼
                                                                                  COMPLETED
```
Additional transitions:
- `RESERVED` → `CANCELLED` (before entry, subject to cancellation policy)
- `RESERVED` → `NO_SHOW` (if not entered within configurable no-show window)

---

## 6. Non-Functional Requirements
- **Security**: Argon2id, short-lived JWTs, refresh rotation, rate limiting, strict CORS, security headers, no card data stored, no trust in client-side payment redirects.
- **Data Integrity**: ACID transactions, row-level locking (`FOR UPDATE`), idempotency keys for payments and webhooks.
- **Observability**: Structured JSON logging with correlation/request IDs, health & readiness endpoints.
- **UI/UX**: Light-first commercial SaaS aesthetic (white/soft-gray surfaces, dark navy text, blue accent), responsive across desktop/tablet/mobile, full loading/empty/error states.
