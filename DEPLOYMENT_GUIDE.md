# PARKFLOW — Production Deployment Guide

## 1. Environment Hardening
- Set `APP_ENV=production` and `DEBUG=false`.
- Generate 64+ character random secrets for `SECRET_KEY` and `QR_HMAC_SECRET`.
- Set `ALLOWED_ORIGINS` to your exact HTTPS domain(s).
- Configure live SSLCommerz credentials (`SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWD`, `SSLCOMMERZ_SANDBOX=false`, `SSLCOMMERZ_MOCK_MODE=false`).

## 2. Database & Migrations
- Use managed PostgreSQL 16+ with SSL enabled and automated daily backups.
- Run `alembic upgrade head` in a release job before rolling out new backend containers.
- Verify the `btree_gist` extension and `excl_no_overlapping_active_reservations` constraint are active.

## 3. Reverse Proxy & TLS
- Terminate TLS (Let's Encrypt / ACM / Cloudflare) in front of Nginx.
- Ensure WebSocket upgrade headers (`Upgrade`, `Connection`) are forwarded for `/api/v1/ws`.
- Keep `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and `Strict-Transport-Security` enabled.

## 4. Background Workers & Scaling
- Run `celery -A app.workers.celery_app worker` with concurrency tuned to CPU cores.
- Run **exactly one** `celery_beat` instance to avoid duplicate periodic tasks.
- Scale FastAPI horizontally behind Nginx; Redis Pub/Sub synchronizes WebSocket events across all workers.
