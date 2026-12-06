# PARKFLOW — System Architecture

## 1. High-Level System Architecture

PARKFLOW uses a modular, containerized, multi-tier architecture designed for strict multi-tenant isolation, ACID booking consistency, real-time event streaming, and hardware extensibility.

```mermaid
flowchart TD
    Client["Web Browser (React + TypeScript SPA)"] -->|"HTTPS / WSS"| Nginx["Nginx Reverse Proxy (TLS, /api, /ws, /)"]
    HW["Hardware / IoT Devices & Simulator"] -->|"HTTPS (X-Device-Code + X-Device-Token)"| Nginx

    Nginx -->|"Static SPA"| Client
    Nginx -->|"/api/* & /ws/*"| API["FastAPI Application (Async REST + WebSockets)"]

    API -->|"asyncpg (ACID + FOR UPDATE)"| PG[("PostgreSQL 16 + btree_gist")]
    API -->|"Cache, Rate Limit, Pub/Sub"| Redis[("Redis 7")]
    API -->|"Enqueue Async Jobs"| Redis

    Redis -->|"Broker"| Worker["Celery Workers (Notifications, Webhooks)"]
    Beat["Celery Beat Scheduler"] -->|"Expire Holds, No-Show, Heartbeats"| Redis
    Worker -->|"Update State"| PG
    Worker -->|"Publish Events"| Redis

    API -->|"Payment / Validation / Refund"| SSL["SSLCommerz Gateway (v4 API / Sandbox)"]
    SSL -->|"Server-to-Server IPN"| Nginx
```

---

## 2. Backend Modular Architecture (FastAPI)

Located in `backend/app/`, organized as a clean layered architecture:

| Layer | Directory | Responsibility |
| :--- | :--- | :--- |
| **API / Transport** | `app/api/v1/` & `app/api/deps.py` | Versioned FastAPI routers (`auth.py`, `organizations.py`, `parking.py`, `reservations.py`, `payments.py`, `hardware.py`, `analytics.py`, `ws.py`), request validation, `get_current_user`, `get_current_tenant`, `require_permissions`, `get_current_device`. |
| **Core Infrastructure** | `app/core/` | `config.py` (`pydantic-settings`), `logging.py` (structured JSON + request IDs), `security.py` (Argon2id, JWT, HMAC-SHA256), `rbac.py` (permission matrix & location scoping), `rate_limit.py` (Redis sliding window), `websocket.py` (room manager + Redis Pub/Sub), `exceptions.py`. |
| **Database Layer** | `app/db/` | `session.py` (SQLAlchemy 2 async engine & session factory), `base.py` (`TenantMixin`, `TimestampMixin`, UUID PKs), `seed.py` (idempotent demo/dev data), Alembic migrations. |
| **Domain Models** | `app/models/` | SQLAlchemy ORM models partitioned by domain: `auth.py`, `organization.py`, `parking.py`, `reservation.py`, `payment.py`, `hardware.py`, `enums.py`. |
| **Schemas (DTOs)** | `app/schemas/` | Pydantic v2 request/response schemas with strict field validation, enum constraints, and standard pagination/error envelopes. |
| **Business Services** | `app/services/` | Pure transactional business logic: `auth_service.py`, `pricing_service.py`, `reservation_service.py` (`FOR UPDATE` holds, QR generation, entry/exit), `payment_gateway.py` (`PaymentGatewayInterface` + `SSLCommerzAdapter`), `payment_service.py`, `audit_service.py`. |
| **Background Workers** | `app/workers/` | `celery_app.py` and `tasks.py` for Celery Beat periodic jobs (expire `HELD` slots, mark `NO_SHOW`, flag offline devices) and async notifications. |

### Key Backend Architectural Patterns
- **Dependency-Injected Tenant Context**: Every tenant endpoint resolves `organization_id` from the verified JWT/membership and passes it explicitly into service and query layers.
- **Transactional State Transitions**: Booking holds, QR entry/exit, and payment confirmations execute inside explicit async DB transactions with `SELECT ... FOR UPDATE` row locks.
- **Gateway Abstraction**: `PaymentGatewayInterface` decouples core reservation/payment orchestration from `SSLCommerzAdapter` (supporting live, sandbox, and deterministic offline mock modes).

---

## 3. Frontend Architecture (React + TypeScript)

Located in `frontend/src/`, built with Vite, React 18, TypeScript, Tailwind CSS, shadcn/ui-style primitives, TanStack Query, React Router, and Leaflet:

| Directory | Purpose |
| :--- | :--- |
| `app/` | Application bootstrap, `AuthContext.tsx` (JWT + refresh rotation + active tenant/role), Router configuration, `QueryClientProvider`. |
| `components/` | Reusable UI primitives (`ui.tsx`), `AppShell.tsx` (role-aware sidebar + topbar), DataTable, StatusBadge, KPI cards, Leaflet MapPicker, QR display/scanner modals. |
| `features/` | Vertical domain slices: |
| ↳ `auth/` | `LoginPage.tsx` (login, registration, session handling). |
| ↳ `dashboard/` | `DashboardPage.tsx` (real-time KPIs, occupancy charts, recent gate events). |
| ↳ `locations/` | `LocationsPage.tsx` (Location CRUD, Leaflet map, Floor/Zone/Slot hierarchy & visual slot grid). |
| ↳ `reservations/` | `BookParkingPage.tsx` (availability search, hold & SSLCommerz checkout, QR ticket) & `ReservationsPage.tsx` (lifecycle table, walk-ins, cancellations). |
| ↳ `gate/` | `GateConsolePage.tsx` (high-contrast Gate Operator Console for QR scan/verify entry & exit, barrier override, walk-in issuance, live feed). |
| ↳ `payments/` | `PaymentsPage.tsx` (transaction ledger, SSLCommerz callback handling, refund requests & Finance Manager approvals). |
| ↳ `hardware/` | `HardwarePage.tsx` (device registry, heartbeat status, simulator control). |
| ↳ `analytics/` | `AnalyticsPage.tsx` (revenue & occupancy reports, CSV export). |
| ↳ `admin/` | `AdminPage.tsx` (organization settings, subscription plans, RBAC users, audit logs). |
| `lib/` | `api.ts` (typed Axios client with automatic token refresh interceptor), WebSocket client hook, date/currency formatters. |
| `types/` | `api.ts` (TypeScript interfaces mirroring backend Pydantic schemas). |

---

## 4. Real-Time Event Flow (WebSockets + Redis Pub/Sub)

1. A state-changing action (slot hold, payment confirmed, QR entry/exit, sensor occupancy change) commits to PostgreSQL.
2. The backend service publishes a JSON event to Redis Pub/Sub channel `parkflow:events:{organization_id}`.
3. All FastAPI WebSocket workers subscribe to Redis Pub/Sub and fan out messages to authenticated WebSocket clients in that organization's room.
4. The frontend invalidates relevant TanStack Query caches and updates live occupancy grids, KPIs, and gate feeds without polling.

---

## 5. Hardware & IoT Integration Architecture

Devices (`QR_SCANNER`, `BARRIER_GATE`, `PARKING_SENSOR`, `IOT_GATEWAY`, `MQTT_BRIDGE`) register per organization and location with a unique `device_code` and hashed `device_secret`, authenticating via `X-Device-Code` and `X-Device-Token` headers.

```mermaid
sequenceDiagram
    participant Gate as "QR Scanner / Barrier Gate"
    participant Sensor as "Parking Slot Sensor"
    participant API as "FastAPI Hardware API"
    participant DB as "PostgreSQL"
    participant Redis as "Redis Pub/Sub"
    participant UI as "Gate Operator Dashboard"

    Note over Gate,API: "1. Periodic Heartbeat (every 30-60s)"
    Gate->>API: "POST /api/v1/hardware/heartbeat (X-Device-Code, X-Device-Token)"
    API->>DB: "Update last_seen_at & status=ONLINE"
    API-->>Gate: "200 OK {status: ack}"

    Note over Sensor,UI: "2. Ultrasonic / Loop Sensor Event"
    Sensor->>API: "POST /api/v1/hardware/sensor-event {slot_id, occupied: true}"
    API->>DB: "Update parking_slots.occupancy_status"
    API->>Redis: "Publish slot.occupancy_changed"
    Redis-->>UI: "WebSocket push -> Live Grid Update"

    Note over Gate,UI: "3. QR Gate Scan & Barrier Command"
    Gate->>API: "POST /api/v1/hardware/gate-scan {qr_token, direction: ENTRY}"
    API->>DB: "FOR UPDATE: Verify QR + Reservation -> USED_ENTRY / OCCUPIED"
    API->>DB: "Insert immutable gate_access_logs"
    API->>Redis: "Publish gate.entry_granted"
    Redis-->>UI: "WebSocket push -> Live Gate Feed"
    API-->>Gate: "200 OK {decision: OPEN_BARRIER, booking_ref, slot_number}"
```

A standalone Python **Hardware Simulator** (`hardware_simulator/simulator.py`) simulates QR scanners, barrier gates, and parking sensors against the live API for end-to-end verification.
