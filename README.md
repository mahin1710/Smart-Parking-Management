# PARKFLOW — Commercial Smart Parking Management SaaS

**PARKFLOW** is an end-to-end, multi-tenant **Smart Parking Management SaaS** platform engineered for parking operators, shopping malls, hospitals, airports, and commercial complexes.

From self-serve business onboarding and subscription billing to interactive slot inventory, concurrency-safe reservations, SSLCommerz payments, cryptographic QR gate access, real-time WebSocket operations, and extensible IoT/hardware integration, PARKFLOW provides everything required to operate modern commercial parking facilities from a single unified platform.

---

## Project Overview

Traditional parking facilities struggle with manual ticketing, double-booked bays, revenue leakage, and disconnected hardware. **PARKFLOW** solves this with a clean modular architecture:

1. **For Parking Operators & Businesses**: Self-serve onboarding with configurable SaaS plans (`STARTER`, `BUSINESS`, `ENTERPRISE`), 14-day free trials, business verification, staff RBAC across 8 roles, multi-location slot mapping, dynamic pricing, and automated invoice/subscription management.
2. **For Drivers & Customers**: Map-based parking discovery, real-time bay availability, temporary slot holds, vehicle registration, itemized checkout via SSLCommerz, instant QR tickets (printable & emailed), and self-service booking/cancellation history.
3. **For Gate, Security & Finance Teams**: Dedicated Gate Operator QR entry/exit verification with automatic overstay fee calculation, replay-attack protection, manual exception audit logging, live WebSocket occupancy monitoring, and full financial reconciliation & refund workflows.

---

## Core Features

- **Multi-Tenant SaaS & Business Onboarding**: Strict `organization_id` isolation across APIs and queries, self-serve business registration (`POST /api/v1/organizations/onboard`), business profile & Super Admin verification (`PENDING` / `VERIFIED` / `REJECTED`), configurable subscription plans, quota enforcement (`locations`, `slots`, `staff`, `devices`) with strict data preservation on downgrade/expiry, and billing/invoice history.
- **8-Role RBAC & Security**: Platform Super Admin, Parking Business Owner, Organization Admin, Location Manager, Finance Manager, Gate Operator, Security Staff, and Customer — backed by Argon2id password hashing, JWT access tokens, refresh token rotation with theft detection, and rate limiting.
- **Parking Topology & Inventory**: Multi-location management with Leaflet maps, floors, zones, 6 slot categories (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`), operating hours, and a 5-color live layout grid.
- **Concurrency-Safe Booking Engine**: `HELD → PAYMENT_PENDING → RESERVED → OCCUPIED → COMPLETED` lifecycle with PostgreSQL row-level locking, overlap protection, idempotency keys, configurable cancellation/refund policy, and automatic hold/no-show expiration.
- **Cryptographic QR Access Control**: HMAC-SHA256 signed, SHA-256 hashed single-use QR tickets, replay protection, overstay fee calculation & settlement, printable passes, and immutable `gate_access_logs`.
- **SSLCommerz Payment & Finance Suite**: `PaymentGatewayInterface` + `SSLCommerzAdapter`, server-side IPN/callback verification, itemized pricing engine (peak, weekend, EV, tax/VAT, service fee), printable receipts, payment reconciliation, refund approvals, and Finance Dashboard.
- **Real-Time Operations & Notifications**: FastAPI WebSockets + Redis Pub/Sub multi-instance distribution, automatic polling fallback, notification preferences, and email delivery retry worker.
- **Extensible Hardware & IoT Layer**: `DeviceAdapterInterface` (`HTTPDeviceAdapter` with HMAC-SHA256 signing and `MQTTDeviceAdapter`), `hardware_commands` (`PENDING`/`ACKNOWLEDGED`/`FAILED`/`TIMED_OUT`), `hardware_events`, nonce/timestamp replay protection, sensor reconciliation, and local simulator (`hardware_simulator/simulator.py`).
- **Enterprise SaaS UI/UX**: Stripe/Linear-inspired React + Tailwind interface with light and dark themes, collapsible sidebar navigation, skeleton loaders, toast notifications, and role-aware dashboards.

---

## Architecture & Technology Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2 (Async), Alembic, Pydantic v2, Celery, Argon2id (`argon2-cffi`), PyJWT.
- **Database & Cache**: PostgreSQL 16 (`btree_gist`), Redis 7 (Pub/Sub, Rate Limiting, Celery Broker).
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Leaflet, `qrcode.react`.
- **Infrastructure**: Docker, Docker Compose, Nginx reverse proxy.

---

## Quick Start (Local Development)

### 1. Backend Setup
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Interactive API docs are at `http://localhost:8000/docs` and `http://localhost:8000/redoc`.

---

## Environment Variables
Copy `.env.example` to `.env` and configure:
- `APP_ENV` (`development` | `production`), `DEBUG` (`true` | `false`)
- `SECRET_KEY`, `QR_HMAC_SECRET` (64+ chars in production; startup fails in `production` if left at `dev-` defaults)
- `DATABASE_URL` (`postgresql+asyncpg://...`), `SYNC_DATABASE_URL` (`postgresql+psycopg://...`)
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- `ALLOWED_ORIGINS`
- `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWD`, `SSLCOMMERZ_SANDBOX`, `SSLCOMMERZ_MOCK_MODE`
- `PAYMENT_CALLBACK_BASE_URL`, `FRONTEND_BASE_URL`

---

## Test Execution
```bash
# Backend unit, integration, concurrency, security, subscription & RBAC tests (26 tests)
cd backend
python -m pytest -v

# Frontend TypeScript check & production build
cd frontend
npm run build

# Playwright UI smoke test (requires running frontend/backend)
npx playwright test
```

---

## Documentation Index

- **Architecture & APIs**: [System Architecture](SYSTEM_ARCHITECTURE.md) · [Database Design](DATABASE_DESIGN.md) · [API Specification](API_SPECIFICATION.md) · [API Documentation](API_DOCUMENTATION.md)
- **Security & Hardware**: [Security Plan](SECURITY_PLAN.md) · [Hardware & IoT Protocol](HARDWARE_PROTOCOL.md) · [Hardware Deployment Guide](HARDWARE_DEPLOYMENT_GUIDE.md)
- **Commercial SaaS & Pilot Operations**: [Subscription & Billing](SUBSCRIPTION_BILLING.md) · [Business Implementation Guide](BUSINESS_IMPLEMENTATION_GUIDE.md) · [Business Pilot Plan](BUSINESS_PILOT_PLAN.md) · [Operational SOP](OPERATIONAL_SOP.md) · [User Training Guide](USER_TRAINING_GUIDE.md) · [Production Acceptance Checklist](PRODUCTION_ACCEPTANCE_CHECKLIST.md)
- **Deployment & Status**: [Production Deployment Guide](DEPLOYMENT_GUIDE.md) · [Development Status](DEVELOPMENT_STATUS.md)
