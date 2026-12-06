# PARKFLOW — Development Roadmap, Risk Analysis & Implementation Checklist

## 1. Phased Implementation Roadmap

### Phase 1: Foundation, Project Structure & Infrastructure
- Initialize backend (`backend/`) with FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Celery, Redis, structured logging.
- Initialize frontend (`frontend/`) with Vite, React, TypeScript, Tailwind CSS, shadcn/ui components, React Router, TanStack Query.
- Create Dockerfiles, `docker-compose.yml`, `nginx.conf`, `.env.example`.
- Verify backend health check and frontend build.

### Phase 2: Database Schema, Migrations & Seed Data
- Implement all 19 SQLAlchemy models (`organizations`, `subscription_plans`, `users`, `organization_memberships`, `refresh_tokens`, `parking_locations`, `parking_floors`, `parking_zones`, `parking_slots`, `pricing_policies`, `vehicles`, `reservations`, `qr_tickets`, `gate_access_logs`, `payments`, `refunds`, `hardware_devices`, `notifications`, `audit_logs`).
- Configure Alembic migrations (including PostgreSQL `btree_gist` exclusion constraint for non-overlapping active reservations).
- Build idempotent development seed script (`app/db/seed.py`) with 2+ independent organizations, all 8 user roles, locations, floors, zones, slots, pricing policies, sample reservations, and hardware devices.

### Phase 3: Authentication, RBAC & Multi-Tenant Isolation
- Argon2id password hashing (`argon2-cffi`).
- Short-lived JWT access tokens + rotating refresh tokens stored hashed in DB/Redis with family revocation.
- `get_current_user`, `get_current_tenant`, `require_permissions` dependencies.
- Rate limiting middleware (Redis-backed with in-memory fallback for tests).
- Organization, Subscription Plan, and User/Membership CRUD endpoints.
- Pytest suite for auth, refresh rotation, RBAC, and cross-tenant isolation.

### Phase 4: Parking Topology, Pricing & Availability Engine
- Location, Floor, Zone, Slot CRUD with tenant & location-manager scoping.
- Dynamic Pricing Engine (base rate, slot category, peak hours, weekend multiplier, daily cap, grace period, overstay calculation).
- Real-time availability search endpoint.
- Vehicle & Customer management endpoints.

### Phase 5: Booking Lifecycle, QR Ticketing & Gate Operations
- Transactional slot hold (`HELD`) with `FOR UPDATE` locking and configurable expiration.
- Walk-in parking issuance (`WALK_IN` -> `OCCUPIED`).
- Cryptographic QR ticket generation (HMAC + SHA-256 hashed opaque token) upon payment confirmation.
- QR Entry & Exit verification endpoints with replay protection, overstay fee calculation, and `gate_access_logs`.
- Celery Beat tasks for automatic hold expiration and no-show marking.

### Phase 6: Payment Abstraction (SSLCommerz) & Refunds
- `PaymentGatewayInterface` + `SSLCommerzAdapter` (Bangladesh SSLCommerz v4 API + deterministic sandbox simulator).
- Payment initiation, idempotency key enforcement, server-side IPN/callback verification.
- Refund request, approval/rejection workflow, and status tracking.
- Pytest coverage for double-booking prevention, QR replay protection, and payment verification.

### Phase 7: Real-Time WebSockets, Hardware Integration & Analytics
- Redis Pub/Sub + WebSocket manager for live occupancy, reservations, gate events, and KPIs.
- Hardware device registry, device token authentication, heartbeat, sensor-event, and gate-scan endpoints.
- Standalone Python Hardware Simulator (`hardware_simulator/simulator.py`).
- Reports & Analytics endpoints (revenue, occupancy, peak hours, CSV export) + Audit logs + Notifications.

### Phase 8: Commercial SaaS Frontend (React + TypeScript)
- Light-first commercial SaaS UI (white/soft-gray surfaces, dark navy text, blue accent).
- Role-aware AppShell, Auth pages, Real-Time Dashboard, Leaflet Map & Location/Floor/Zone/Slot Builder.
- Customer Booking & Hold Checkout flow (with SSLCommerz sandbox flow & QR Ticket display).
- Gate Operator Console (QR scan/verify, walk-in entry, manual barrier override, live feed).
- Payments & Refunds Console, Hardware & Simulator Monitor, Analytics & CSV Export, Admin/RBAC/Audit Logs/Settings.

### Phase 9: End-to-End Verification & Documentation
- Full Pytest backend test suite execution.
- Frontend TypeScript type-check & production Vite build.
- Playwright end-to-end UI tests.
- Complete documentation: `README.md`, `INSTALLATION_GUIDE.md`, `DEPLOYMENT_GUIDE.md`, `BUSINESS_IMPLEMENTATION.md`, `API_DOCUMENTATION.md`.

---

## 2. Risk, Conflict, Scalability & Gap Analysis

### 2.1 Technical Risks
1. **Race Conditions on Concurrent Slot Holds**: Two users requesting the same slot at the same millisecond.
   - *Mitigation*: Acquire `SELECT ... FROM parking_slots FOR UPDATE` before checking overlap, backed by PostgreSQL `btree_gist` exclusion constraint as an unbreakable DB-level safety net.
2. **Payment Webhook / Hold Expiry Race**: SSLCommerz IPN arrives right as Celery Beat expires a `PAYMENT_PENDING` or `HELD` reservation.
   - *Mitigation*: Use `FOR UPDATE` on `reservations` in both the IPN handler and the Celery expiry task; allow a short payment-grace buffer on `PAYMENT_PENDING` before Celery expires it, and if a late IPN arrives for an expired reservation, auto-flag for refund/reconciliation.
3. **Refresh Token Theft / Replay**: Compromised refresh token reused by attacker.
   - *Mitigation*: Store `family_id` on `refresh_tokens`; any reuse of a previously rotated token immediately revokes the entire family.
4. **SQLite vs. PostgreSQL Parity in Local Tests**: `btree_gist` exclusion constraints and `TSTZRANGE` are PostgreSQL-specific.
   - *Mitigation*: Enforce service-layer overlap checks inside transactions in addition to the PostgreSQL exclusion constraint, and run integration tests against PostgreSQL 16 in CI/Docker.

### 2.2 Business Logic Conflicts
1. **Walk-In vs. Upcoming Online Reservation**: A walk-in vehicle is assigned a slot that is currently `VACANT`, but has an upcoming `RESERVED` booking in 30 minutes.
   - *Resolution*: Walk-in slot assignment must query availability for `[now, now + default_walkin_buffer)` (e.g., 2–4 hours) and prioritize slots with no upcoming reservations, or alert the Gate Operator.
2. **Overstay Blocking Next Reserved Customer**: Customer A overstays in Slot S1, while Customer B has a `RESERVED` booking for S1 starting now.
   - *Resolution*: Implement a **Slot Reallocation / Buffer Policy** at gate entry—if S1 is still `OCCUPIED`, the Gate Operator/system can reassign Customer B to an equivalent `VACANT` slot in the same zone/category, while charging Customer A's overstay fee on exit.
3. **Partial Refund vs. Overstay Settlement**: Customer pays online, cancels or exits early, or incurs overstay fees settled in cash at the gate.
   - *Resolution*: Keep `payments` as an append-only ledger (multiple payment rows per reservation are allowed: initial online payment + exit overstay settlement).
4. **Sensor Occupancy vs. Reservation State**: An ultrasonic sensor reports `OCCUPIED` (e.g., someone parked in the wrong slot) while no `OCCUPIED` reservation exists.
   - *Resolution*: Track `parking_slots.occupancy_status` separately from `reservations.status` and surface a "Mis-parked / Unauthorized Occupancy" alert on the Gate/Security dashboard.

### 2.3 Scalability Issues
1. **WebSocket Fan-Out Across Multiple API Workers**: In-memory WebSocket connection dicts do not share state across Uvicorn/Gunicorn workers.
   - *Mitigation*: Use Redis Pub/Sub (`parkflow:events:{org_id}`) so every worker subscribes and pushes to its locally connected sockets.
2. **High-Frequency IoT Heartbeats & Sensor Events**: Hundreds of sensors sending heartbeats every 30s can saturate PostgreSQL writes.
   - *Mitigation*: Rate-limit hardware endpoints, debounce unchanged sensor states in Redis, and batch/throttle `last_seen_at` DB updates.
3. **Analytics Queries on Large `gate_access_logs` / `payments` Tables**: Full-table aggregations degrade over time.
   - *Mitigation*: Add composite indexes on `(organization_id, created_at)` and `(organization_id, location_id, status)`, and use date-bounded queries.

### 2.4 Missing Requirements Identified
1. **Overstay Online Settlement Flow**: Currently exit overstay can be flagged as `PAYMENT_REQUIRED` at the gate; we should explicitly support both **Gate Cash/POS Settlement** and **Customer In-App Overstay Payment Link** before barrier open.
2. **Slot Reassignment on Overstay Conflict**: Automated or one-click Gate Operator slot reassignment when a reserved slot is occupied by an overstaying vehicle.
3. **Subscription Quota Enforcement**: Middleware/service checks enforcing `max_locations`, `max_slots`, and `max_devices` from `subscription_plans` on resource creation.
4. **Offline Gate Fallback Mode**: If internet/API connectivity drops at a physical gate, Gate Operators need an emergency manual override log or cached valid-QR list.
5. **Timezone Localization**: All DB timestamps are UTC, but peak-hour pricing rules (`peak_start_hour`, `peak_end_hour`) must evaluate against `organizations.timezone` (e.g., `Asia/Dhaka`), not UTC.

---

## 3. Master Implementation Checklist

- [ ] **Architecture & Docs Approved** (`PROJECT_REQUIREMENTS.md`, `SYSTEM_ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `API_SPECIFICATION.md`, `SECURITY_PLAN.md`, `DEVELOPMENT_ROADMAP.md`)
- [ ] **Infrastructure & Containers**: `docker-compose.yml`, backend & frontend Dockerfiles, Nginx reverse proxy, `.env.example`
- [ ] **Database & Migrations**: All 19 SQLAlchemy models, Alembic migrations with `btree_gist`, idempotent `seed.py`
- [ ] **Auth & Multi-Tenancy**: Argon2id, JWT + refresh rotation, RBAC + location scoping, rate limiting
- [ ] **Parking & Pricing**: Topology CRUD, dynamic pricing (with org timezone evaluation), availability search
- [ ] **Reservations & QR Gate**: `FOR UPDATE` holds, walk-ins, HMAC/SHA-256 QR tickets, single-use entry, overstay exit, Celery Beat expiry/no-show
- [ ] **Payments (SSLCommerz)**: `PaymentGatewayInterface`, `SSLCommerzAdapter`, idempotency, IPN validation, refunds
- [ ] **Real-Time & Hardware**: Redis Pub/Sub + WebSockets, device auth, heartbeat/sensor/gate-scan APIs, Python simulator
- [ ] **Frontend SaaS UI**: Auth, Dashboard, Locations/Map/Slot Grid, Booking/Checkout/QR, Gate Console, Payments/Refunds, Hardware, Analytics, Admin
- [ ] **Verification**: Pytest suite, TypeScript/Vite build, Playwright E2E tests
