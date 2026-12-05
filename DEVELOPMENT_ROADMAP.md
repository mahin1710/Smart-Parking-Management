# PARKFLOW — Development Roadmap

## Phase 1: Foundation, Project Structure & Infrastructure
- Initialize backend (`backend/`) with FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Celery, Redis, structured logging.
- Initialize frontend (`frontend/`) with Vite, React, TypeScript, Tailwind CSS, shadcn/ui components, React Router, TanStack Query.
- Create Dockerfiles, `docker-compose.yml`, `nginx.conf`, `.env.example`.
- Verify backend health check and frontend build.

## Phase 2: Database Schema, Migrations & Seed Data
- Implement all SQLAlchemy models (`organizations`, `subscription_plans`, `users`, `organization_memberships`, `refresh_tokens`, `parking_locations`, `parking_floors`, `parking_zones`, `parking_slots`, `pricing_policies`, `vehicles`, `reservations`, `qr_tickets`, `gate_access_logs`, `payments`, `refunds`, `hardware_devices`, `notifications`, `audit_logs`).
- Configure Alembic migrations (including PostgreSQL `btree_gist` exclusion constraint for non-overlapping active reservations).
- Build idempotent development seed script (`app/db/seed.py`) with 2+ independent organizations, all 8 user roles, locations, floors, zones, slots, pricing policies, sample reservations, and hardware devices.

## Phase 3: Authentication, RBAC & Multi-Tenant Isolation
- Argon2id password hashing (`argon2-cffi`).
- Short-lived JWT access tokens + rotating refresh tokens stored hashed in DB/Redis with family revocation.
- `get_current_user`, `get_current_tenant`, `require_permissions` dependencies.
- Rate limiting middleware (Redis-backed with in-memory fallback for tests).
- Organization, Subscription Plan, and User/Membership CRUD endpoints.
- Pytest suite for auth, refresh rotation, RBAC, and cross-tenant isolation.

## Phase 4: Parking Topology, Pricing & Availability Engine
- Location, Floor, Zone, Slot CRUD with tenant & location-manager scoping.
- Dynamic Pricing Engine (base rate, slot category, peak hours, weekend multiplier, daily cap, grace period, overstay calculation).
- Real-time availability search endpoint.
- Vehicle & Customer management endpoints.

## Phase 5: Booking Lifecycle, QR Ticketing & Gate Operations
- Transactional slot hold (`AVAILABLE` → `HELD`) with `FOR UPDATE` locking and configurable expiration.
- Walk-in parking issuance (`WALK_IN` → `OCCUPIED`).
- Cryptographic QR ticket generation (HMAC + SHA-256 hashed opaque token) upon payment confirmation.
- QR Entry & Exit verification endpoints with replay protection, overstay fee calculation, and `gate_access_logs`.
- Celery Beat tasks for automatic hold expiration and no-show marking.

## Phase 6: Payment Abstraction (SSLCommerz) & Refunds
- `PaymentGatewayInterface` + `SSLCommerzAdapter` (Bangladesh SSLCommerz v4 API + deterministic sandbox simulator).
- Payment initiation, idempotency key enforcement, server-side IPN/callback verification.
- Refund request, approval/rejection workflow, and status tracking.
- Pytest coverage for double-booking prevention, QR replay protection, and payment verification.

## Phase 7: Real-Time WebSockets, Hardware Integration & Analytics
- Redis Pub/Sub + WebSocket manager for live occupancy, reservations, gate events, and KPIs.
- Hardware device registry, device token authentication, heartbeat, sensor-event, and gate-scan endpoints.
- Standalone Python Hardware Simulator (`hardware_simulator/simulator.py`).
- Reports & Analytics endpoints (revenue, occupancy, peak hours, CSV export) + Audit logs + Notifications.

## Phase 8: Commercial SaaS Frontend (React + TypeScript)
- Light-first commercial SaaS UI (white/soft-gray surfaces, dark navy text, blue accent).
- Role-aware AppShell, Auth pages, Real-Time Dashboard, Leaflet Map & Location/Floor/Zone/Slot Builder.
- Customer Booking & Hold Checkout flow (with SSLCommerz sandbox flow & QR Ticket display).
- Gate Operator Console (QR scan/verify, walk-in entry, manual barrier override, live feed).
- Payments & Refunds Console, Hardware & Simulator Monitor, Analytics & CSV Export, Admin/RBAC/Audit Logs/Settings.

## Phase 9: End-to-End Verification & Documentation
- Full Pytest backend test suite execution.
- Frontend TypeScript type-check & production Vite build.
- Playwright end-to-end UI tests.
- Complete documentation: `README.md`, `INSTALLATION_GUIDE.md`, `DEPLOYMENT_GUIDE.md`, `BUSINESS_IMPLEMENTATION.md`, `API_DOCUMENTATION.md`.
