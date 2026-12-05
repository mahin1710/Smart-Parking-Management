# PARKFLOW — System Architecture

## 1. High-Level Architecture
PARKFLOW uses a modular, containerized, multi-tier architecture:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Nginx Reverse Proxy                             │
│         (TLS termination, /api -> FastAPI, /ws -> WebSocket, / -> SPA)  │
└───────────────┬─────────────────────────────────────────┬───────────────┘
                │                                         │
                ▼                                         ▼
┌───────────────────────────────┐         ┌───────────────────────────────┐
│   React + TypeScript SPA      │         │    FastAPI Application        │
│   (Vite, Tailwind, shadcn/ui, │         │    (REST API + WebSockets)    │
│    TanStack Query, Leaflet)   │         │    Modular Clean Architecture │
└───────────────────────────────┘         └───┬──────────┬──────────┬─────┘
                                              │          │          │
                                  ┌───────────┘          │          └───────────┐
                                  ▼                      ▼                      ▼
                        ┌──────────────────┐   ┌──────────────────┐   ┌──────────────────┐
                        │   PostgreSQL 16  │   │     Redis 7      │   │  Celery Workers  │
                        │ (Primary ACID DB)│   │ (Pub/Sub, Cache, │   │  & Celery Beat   │
                        │                  │   │  Rate Limit,     │   │ (Hold Expiry,    │
                        └──────────────────┘   │  Celery Broker)  │   │  No-Show, Tasks) │
                                               └──────────────────┘   └──────────────────┘
                                                         ▲
                                                         │
                                               ┌─────────┴────────┐
                                               │ Hardware / IoT   │
                                               │ Simulator &      │
                                               │ MQTT / HTTP API  │
                                               └──────────────────┘
```

---

## 2. Backend Modular Architecture (FastAPI)
Located in `backend/app/`:
- `core/`: Configuration (`pydantic-settings`), structured logging, security (Argon2id, JWT, HMAC, rate limiting), Redis client, WebSocket manager, exceptions.
- `db/`: SQLAlchemy 2 async engine/session, base mixins (`TenantMixin`, `TimestampMixin`), Alembic migrations.
- `models/`: SQLAlchemy ORM models partitioned by domain (`auth.py`, `organization.py`, `parking.py`, `reservation.py`, `payment.py`, `hardware.py`, `audit.py`).
- `schemas/`: Pydantic v2 request/response DTOs with strict validation.
- `repositories/`: Data-access layer enforcing `organization_id` scoping on every tenant query.
- `services/`: Pure business logic (pricing calculator, booking state machine with `FOR UPDATE` locking, QR token service, SSLCommerz payment adapter, hardware dispatcher, analytics).
- `api/v1/`: Versioned FastAPI routers + RBAC/tenant dependencies (`require_permissions`, `get_current_tenant`).
- `workers/`: Celery app, scheduled beat tasks (expire holds, mark no-shows, check device heartbeats), async notification tasks.

---

## 3. Frontend Architecture (React + TypeScript)
Located in `frontend/src/`:
- `app/`: Router configuration, AuthProvider, TenantContext, WebSocketProvider, QueryClient.
- `components/`: Reusable UI primitives (shadcn/ui style), DataTable, StatusBadge, KPI cards, MapPicker (Leaflet), QR display/scanner modal, AppShell (sidebar + topbar).
- `features/`: Domain modules:
  - `auth/`: Login, Register, Token refresh interceptor.
  - `dashboard/`: Real-time KPIs, occupancy charts, recent gate events.
  - `locations/`: Location CRUD, Leaflet map view, Floor/Zone/Slot hierarchy & visual slot grid.
  - `reservations/`: Availability search, Hold & Checkout flow, Reservation lifecycle table, Walk-in creation.
  - `gate/`: Gate Operator Console (QR scan/verify entry & exit, barrier trigger, live feed).
  - `payments/`: SSLCommerz checkout initiation, callback handler, transaction ledger, refund requests/approvals.
  - `hardware/`: Device registry, heartbeat status, simulator control panel.
  - `analytics/`: Revenue & occupancy reports, CSV export.
  - `admin/`: Organization management, subscription plans, RBAC users, audit logs, settings.
- `lib/`: Typed Axios API client (with automatic refresh-token rotation), WebSocket hook, formatting utilities.

---

## 4. Real-Time Event Flow
1. A reservation is held, paid, entered, or exited in FastAPI.
2. The service commits the PostgreSQL transaction and publishes an event to Redis Pub/Sub channel `parkflow:events:{organization_id}`.
3. All FastAPI WebSocket workers subscribe to Redis Pub/Sub and fan out messages to authenticated clients in that organization's room (and location-specific rooms).
4. Frontend `useRealtimeEvents` invalidates relevant TanStack Query caches and updates live occupancy/gate feeds immediately.

---

## 5. Payment Gateway Abstraction (SSLCommerz)
- `PaymentGatewayInterface` defines `initiate_payment()`, `verify_payment()`, and `initiate_refund()`.
- `SSLCommerzAdapter` implements Bangladesh's SSLCommerz v4 API (with sandbox & live mode, plus a deterministic local sandbox mock mode when external credentials are not configured so end-to-end testing works offline).
- Idempotency keys (`idempotency_key` unique per payment attempt) prevent duplicate charges.
- Frontend redirects never confirm payment; only server-side IPN/callback verification against SSLCommerz's Validation API transitions `PAYMENT_PENDING` → `RESERVED` and issues the QR ticket.

---

## 6. Hardware & IoT Integration Architecture
- Devices register per organization and location with a unique `device_code` and hashed `device_secret`.
- Devices authenticate via `X-Device-Code` + `X-Device-Token` headers.
- Supported device types: `QR_SCANNER`, `BARRIER_GATE`, `PARKING_SENSOR`, `IOT_GATEWAY`, `MQTT_BRIDGE`.
- Endpoints:
  - `POST /api/v1/hardware/heartbeat` — updates `last_seen_at` and telemetry.
  - `POST /api/v1/hardware/sensor-event` — updates slot occupancy from ultrasonic/loop sensors.
  - `POST /api/v1/hardware/gate-scan` — submits scanned QR token to backend for entry/exit verification and receives barrier open/deny command.
- A standalone Python **Hardware Simulator** (`hardware_simulator/simulator.py`) simulates QR scanners, barrier gates, and parking sensors against the live API.
