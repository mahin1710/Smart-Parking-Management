# PARKFLOW — Installation Guide

## Option 1: Docker Compose (Recommended for Full Stack)
1. Copy `.env.example` to `.env` and update `SECRET_KEY` and `QR_HMAC_SECRET`.
2. Start all services (PostgreSQL 16, Redis 7, FastAPI, Celery Worker, Celery Beat, React SPA, Nginx):
   ```bash
   docker compose up -d --build
   ```
3. Access the platform:
   - Frontend SaaS App: `http://localhost`
   - FastAPI Swagger Docs: `http://localhost/docs`

## Option 2: Local Development (Without Docker)
### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Hardware Simulator
```bash
python hardware_simulator/simulator.py --device-code DEV-GUL-QR-01 --device-token dev-secret-gul-qr-01 heartbeat
```

### Seeded Demo Credentials
All seeded accounts use password `ParkFlow@2026!`:
- `superadmin@parkflow.io` (Platform Super Admin)
- `owner@dhakametro.bd` (Parking Business Owner)
- `admin@dhakametro.bd` (Organization Admin)
- `manager@dhakametro.bd` (Location Manager)
- `finance@dhakametro.bd` (Finance Manager)
- `gate@dhakametro.bd` (Gate Operator)
- `security@dhakametro.bd` (Security Staff)
- `customer@dhakametro.bd` (Customer)
