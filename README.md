# PARKFLOW — Commercial Smart Parking Management SaaS

**PARKFLOW** is a multi-tenant, commercial-grade Smart Parking Management SaaS platform built for parking operators, shopping malls, hospitals, airports, and office complexes. It combines strict tenant isolation, ACID double-booking prevention, cryptographic QR ticketing, SSLCommerz payment processing, real-time WebSocket dashboards, and an extensible IoT/hardware integration layer.

---

## Core Features
- **Multi-Tenant Architecture**: Mandatory `organization_id` isolation enforced across FastAPI dependencies, services, and SQLAlchemy queries.
- **8-Role RBAC**: Platform Super Admin, Parking Business Owner, Organization Admin, Location Manager, Finance Manager, Gate Operator, Security Staff, and Customer.
- **Parking Topology & Inventory**: Multi-location management with Leaflet maps, floors, zones, 6 slot categories (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`), operating hours, and 5-color live layout grid.
- **Concurrency-Safe Booking Engine**: `HELD → PAYMENT_PENDING → RESERVED → OCCUPIED → COMPLETED` with PostgreSQL `SELECT ... FOR UPDATE`, `btree_gist` overlap exclusion, idempotency keys, configurable cancellation/refund policy, and Celery Beat hold/no-show expiration.
- **Cryptographic QR Access Control**: HMAC-SHA256 signed, SHA-256 hashed single-use QR tickets, replay protection, overstay fee calculation & settlement, printable passes, and immutable `gate_access_logs`.
- **SSLCommerz Payment & Finance Suite**: `PaymentGatewayInterface` + `SSLCommerzAdapter`, server-side IPN/callback verification, itemized pricing engine (peak, weekend, EV, tax/VAT, service fee), printable receipts, payment reconciliation, and Finance Dashboard.
- **Real-Time Operations & Notifications**: FastAPI WebSockets + Redis Pub/Sub multi-instance distribution, automatic polling fallback, notification preferences, and email delivery retry worker.
- **Extensible Hardware & IoT Layer**: `DeviceAdapterInterface` (`HTTPDeviceAdapter`, `MQTTDeviceAdapter`), `hardware_commands` (`PENDING`/`ACKNOWLEDGED`/`FAILED`/`TIMED_OUT`), `hardware_events`, nonce/timestamp replay protection, sensor reconciliation, and local simulator (`hardware_simulator/simulator.py`).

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
# Backend unit, integration, concurrency, security & RBAC tests (24 tests)
cd backend
python -m pytest -v

# Frontend TypeScript check & production build
cd frontend
npm run build

# Playwright UI smoke test (requires running frontend/backend)
npx playwright test
```

---

## Deployment & Further Documentation
- [System Architecture](SYSTEM_ARCHITECTURE.md)
- [Database Design](DATABASE_DESIGN.md)
- [API Specification](API_SPECIFICATION.md) & [API Documentation](API_DOCUMENTATION.md)
- [Security Plan](SECURITY_PLAN.md)
- [Hardware & IoT Protocol](HARDWARE_PROTOCOL.md)
- [Production Deployment Guide](DEPLOYMENT_GUIDE.md)
- [Business Implementation Guide](BUSINESS_IMPLEMENTATION_GUIDE.md)
- [Development Status](DEVELOPMENT_STATUS.md)
