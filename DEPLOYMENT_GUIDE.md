# PARKFLOW — Production Deployment, Backup & Rollback Guide

## 1. Environment Hardening
- Copy `.env.example` to `.env` and set `APP_ENV=production` and `DEBUG=false`.
- Generate strong 64+ character secrets for `SECRET_KEY` and `QR_HMAC_SECRET` (the backend enforces this on startup when `APP_ENV=production`).
- Set `ALLOWED_ORIGINS` to your exact HTTPS origin(s), e.g. `https://app.yourdomain.com`.
- Configure live or sandbox SSLCommerz credentials (`SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWD`, `SSLCOMMERZ_SANDBOX`, `SSLCOMMERZ_MOCK_MODE=false`).

## 2. Containerized Deployment (Docker Compose)
```bash
docker compose up -d --build
```
Services started by `docker-compose.yml`:
- `postgres` (PostgreSQL 16 with healthcheck)
- `redis` (Redis 7 with healthcheck)
- `backend` (runs `alembic upgrade head`, `python -m app.db.seed`, and `uvicorn`)
- `celery_worker` (async email retry & background tasks)
- `celery_beat` (run **exactly one** instance for hold expiry, no-shows, and system alerts)
- `frontend` (production Vite build served via Nginx)
- `nginx` (reverse proxy routing `/api/`, `/api/v1/ws`, `/health`, `/docs`, and `/`)

## 3. Database Migrations
Run migrations before rolling out new application containers:
```bash
cd backend
alembic upgrade head
```
Verify PostgreSQL `btree_gist` extension and the `excl_no_overlapping_active_reservations` constraint are active in production.

## 4. TLS, Reverse Proxy & Security Headers
- Terminate TLS (Let's Encrypt / AWS ACM / Cloudflare) in front of `nginx/nginx.conf`.
- Enable `Strict-Transport-Security "max-age=31536000; includeSubDomains" always;` once TLS is active.
- Ensure WebSocket `Upgrade` and `Connection` headers remain enabled on `/api/v1/ws`.

## 5. Health Checks, Logging & Monitoring
- **Liveness**: `GET /health`
- **Readiness**: `GET /health/ready` (verifies PostgreSQL `SELECT 1` and Redis `PING`)
- **Logs**: Structured JSON logs with request/correlation metadata emitted to `stdout` for collection by Docker/CloudWatch/Datadog/Loki.
- **Rate Limiting**: Automatically uses Redis (`parkflow:rl:*`) in multi-worker deployments.

## 6. Backup & Restoration
### Daily PostgreSQL Backup
```bash
docker exec parkflow_postgres pg_dump -U parkflow -Fc parkflow > parkflow_backup_$(date +%F).dump
```
### Restore from Backup
```bash
docker exec -i parkflow_postgres pg_restore -U parkflow -d parkflow --clean --if-exists < parkflow_backup_2026-12-21.dump
```

## 7. Rollback Instructions
1. Stop new backend/worker containers: `docker compose stop backend celery_worker celery_beat`.
2. If a schema migration must be reverted: `alembic downgrade -1` (or restore from the pre-deploy `pg_dump` snapshot).
3. Re-deploy the previous tagged container image and verify `GET /health/ready` returns `{"status": "ok", "database": "ok", "redis": "ok"}`.
