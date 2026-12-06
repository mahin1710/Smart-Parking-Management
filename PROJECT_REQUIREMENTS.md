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
  - Subscription plan & usage limits (locations, slots, devices)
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
1. Valid JWT access token (or device credentials for hardware).
2. Active user & active organization membership.
3. Granular permission check (e.g., `reservations:write`, `refunds:approve`, `gates:operate`) and location-level scoping where applicable.

---

## 4. Functional Modules & Dependencies

### 4.1 Module Catalog
1. **Authentication & Authorization (`auth`)**: Email/password login (Argon2id), JWT short-lived access tokens, refresh-token rotation & revocation (Redis + DB), RBAC permissions, CSRF protection for cookie flows, rate limiting.
2. **Organization & Subscription Management (`organizations`)**: Tenant onboarding, plan tiers (Starter, Growth, Enterprise), location/slot/device quotas, feature flags.
3. **Location, Floor, Zone & Slot Management (`parking`)**: Geo-located parking facilities (Leaflet map coordinates), multi-floor hierarchy, logical zones, slot categories (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`).
4. **Vehicle & Customer Management (`vehicles`)**: Customer profiles, license plate registration, vehicle types, frequent parker history.
5. **Availability & Reservation Engine (`reservations`)**: Real-time availability search, configurable temporary slot holds (`HELD`) with automatic Celery/Redis expiration, double-booking prevention via PostgreSQL `SELECT ... FOR UPDATE` + `btree_gist` exclusion constraints.
6. **Dynamic Pricing Engine (`pricing`)**: Base hourly rates, slot-category multipliers, peak-hour / weekend rules, minimum/maximum daily caps, grace periods, overstay fee calculation.
7. **QR Ticket & Gate Verification (`qr_gate`)**: Cryptographically random opaque tokens (`secrets.token_urlsafe`), HMAC-SHA256 verification payload, single-use entry, controlled exit with overstay settlement, revocation, replay prevention, and immutable `gate_access_logs`.
8. **Payment & Refund System (`payments`)**: Gateway abstraction layer with **SSLCommerz** (Bangladesh) as the primary adapter. Server-side validation API, IPN/webhook signature & amount verification, idempotency keys, refund workflow & status tracking.
9. **Walk-in Parking Management (`walk_in`)**: Instant ticket issuance at entry gate without prior online reservation, occupancy tracking, exit fee calculation & cash/digital settlement.
10. **Gate Operator Dashboard (`gate_ui`)**: Dedicated high-contrast operational view for QR scan/manual entry, barrier control, walk-in issuance, and live gate feed.
11. **Hardware & IoT Integration (`hardware`)**: Device registry (`QR_SCANNER`, `BARRIER_GATE`, `PARKING_SENSOR`, `IOT_GATEWAY`, `MQTT_BRIDGE`), device token auth, heartbeat monitoring, command dispatch, and an interactive Python hardware simulator.
12. **Real-Time Events (`realtime`)**: WebSockets + Redis Pub/Sub for live occupancy updates, reservation state changes, gate entry/exit alerts, payment confirmations, and live KPI updates.
13. **Notifications (`notifications`)**: In-app & event-driven notifications (reservation confirmed, hold expiring, payment receipt, overstay alert).
14. **Reports & Analytics (`analytics`)**: Revenue by location/gateway, occupancy rate trends, peak hours, average duration, refund summaries, CSV export.
15. **Audit Logs & System Settings (`audit`)**: Immutable audit trail for security-sensitive actions, per-organization settings (hold TTL, grace period, currency, timezone).

### 4.2 Module Dependency Graph

```mermaid
flowchart TD
    Auth["Auth & RBAC"] --> Org["Organizations & Subscriptions"]
    Org --> Parking["Parking Topology (Locations/Floors/Zones/Slots)"]
    Org --> Pricing["Dynamic Pricing Engine"]
    Auth --> Vehicles["Customers & Vehicles"]
    Parking --> Reservations["Availability & Reservation Engine"]
    Pricing --> Reservations
    Vehicles --> Reservations
    Reservations --> Payments["Payment & Refund System (SSLCommerz)"]
    Reservations --> QRGate["QR Ticket & Gate Verification"]
    Payments --> QRGate
    Parking --> Hardware["Hardware & IoT Integration"]
    QRGate --> Hardware
    Reservations --> Realtime["Real-Time Events (Redis Pub/Sub + WS)"]
    QRGate --> Realtime
    Payments --> Realtime
    Hardware --> Realtime
    Reservations --> Notifications["Notifications"]
    Payments --> Notifications
    Reservations --> Analytics["Reports & Analytics"]
    Payments --> Analytics
    Auth --> Audit["Audit Logs & Settings"]
    QRGate --> Audit
    Payments --> Audit
```

---

## 5. State Machines

### 5.1 Booking Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> HELD : "Hold Slot (FOR UPDATE)"
    HELD --> PAYMENT_PENDING : "Initiate Checkout"
    HELD --> EXPIRED : "Hold TTL Elapsed (Celery)"
    HELD --> CANCELLED : "User Cancels Hold"

    PAYMENT_PENDING --> RESERVED : "SSLCommerz IPN/Verify Succeeded"
    PAYMENT_PENDING --> CANCELLED : "Payment Failed or Cancelled"
    PAYMENT_PENDING --> EXPIRED : "Payment Timeout"

    RESERVED --> OCCUPIED : "QR Entry Verified (Single-Use)"
    RESERVED --> CANCELLED : "Cancelled Before Entry"
    RESERVED --> NO_SHOW : "No-Show Window Elapsed (Celery)"

    OCCUPIED --> COMPLETED : "QR Exit Verified (+ Overstay Settled)"

    EXPIRED --> [*]
    CANCELLED --> [*]
    NO_SHOW --> [*]
    COMPLETED --> [*]
```

Walk-in bookings bypass `HELD`/`PAYMENT_PENDING`/`RESERVED` and start directly in `OCCUPIED` upon gate issuance, transitioning to `COMPLETED` upon exit settlement.

### 5.2 Parking Slot State Machine

```mermaid
stateDiagram-v2
    [*] --> VACANT : "Slot Created (is_active=true)"
    VACANT --> OCCUPIED : "Gate Entry / Walk-In / Sensor Occupied"
    OCCUPIED --> VACANT : "Gate Exit / Sensor Vacant"
    VACANT --> MAINTENANCE : "Admin Sets Maintenance"
    MAINTENANCE --> VACANT : "Admin Restores Service"
```

> **Note on Slot vs. Reservation State:** `parking_slots.occupancy_status` (`VACANT`, `OCCUPIED`, `MAINTENANCE`) tracks *physical* occupancy (updated by gate entry/exit or ultrasonic/loop sensors), whereas `reservations.status` tracks *time-windowed* bookings (`HELD`, `PAYMENT_PENDING`, `RESERVED`, `OCCUPIED`). A slot can be `VACANT` physically while having future `RESERVED` time windows.

---

## 6. Non-Functional Requirements
- **Security**: Argon2id password hashing, short-lived JWTs (15 min), refresh token rotation with family theft detection, Redis sliding-window rate limiting, strict CORS, security headers, zero cardholder data stored, server-side payment verification only.
- **Data Integrity**: PostgreSQL ACID transactions, row-level locking (`SELECT ... FOR UPDATE`), `btree_gist` exclusion constraints for overlapping active reservations, idempotency keys for payments and webhooks.
- **Performance & Scalability**: Async FastAPI + SQLAlchemy 2 (`asyncpg`), Redis caching/Pub/Sub, horizontal scaling of stateless API workers and Celery workers.
- **Observability**: Structured JSON logging with correlation/request IDs, `/health` and readiness endpoints.
- **UI/UX**: Light-first commercial SaaS aesthetic (white/soft-gray surfaces, dark navy text, blue accent), responsive across desktop/tablet/mobile, full loading/empty/error states.
