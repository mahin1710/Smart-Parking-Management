# PARKFLOW — Production Acceptance & Go-Live Checklist

This checklist must be signed off by the **Parking Business Owner**, **Location Manager**, **Finance Manager**, and **Technical Lead** before switching from Pilot to full Commercial Production.

---

## 1. Security & Environment Verification
- [ ] `APP_ENV=production` and `DEBUG=false` verified in production environment.
- [ ] `SECRET_KEY` and `QR_HMAC_SECRET` rotated to unique >= 64-character random secrets (no `dev-` prefixes).
- [ ] HTTPS/TLS certificates active on Nginx reverse proxy; `wss://` WebSocket upgrade verified.
- [ ] CORS `ALLOWED_ORIGINS` restricted strictly to production frontend domain(s).
- [ ] All 8 RBAC roles tested for cross-tenant isolation and permission boundaries.
- [ ] `/api/v1/health/live` and `/api/v1/health/ready` returning `200 OK` (PostgreSQL + Redis connected).

## 2. Commercial & Subscription Readiness
- [ ] Business profile (`legal_name`, `registration_number`, `tax_id`, contact details) completed.
- [ ] Organization `verification_status = VERIFIED` approved by `PLATFORM_SUPER_ADMIN`.
- [ ] Subscription plan (`STARTER` / `BUSINESS` / `ENTERPRISE`) active with verified Location, Slot, Staff, and Device quotas.
- [ ] Initial `SubscriptionInvoice` history verified in **Admin -> Subscription & Billing**.

## 3. Payment Gateway Validation (SSLCommerz)
- [ ] `SSLCOMMERZ_SANDBOX=false` and `SSLCOMMERZ_MOCK_MODE=false` configured.
- [ ] Live `SSLCOMMERZ_STORE_ID` and `SSLCOMMERZ_STORE_PASSWD` configured in secrets manager.
- [ ] Public IPN/callback endpoints reachable by SSLCommerz servers.
- [ ] **Live Smoke Transaction**: Minimum BDT 10–50 real payment completed, verified server-side, QR ticket issued, and refunded/reconciled in SSLCommerz Merchant Portal.

## 4. Operational & Test Scenario Sign-Off
All 13 scenarios from [OPERATIONAL_SOP.md](file:///c:/Users/mahed/Desktop/Paking%20Management/OPERATIONAL_SOP.md) executed and passed:
- [ ] Normal customer booking & QR delivery
- [ ] Walk-in customer booking
- [ ] Late arrival (within & past `no_show_minutes`)
- [ ] Overstay detection & supplemental payment before exit
- [ ] Customer cancellation & slot release
- [ ] Duplicate QR scan rejection (replay protection)
- [ ] Invalid / tampered QR ticket rejection
- [ ] Internet failure -> LTE failover -> Offline Ledger -> recovery reconciliation
- [ ] Scanner failure -> camera / manual ticket lookup fallback
- [ ] Barrier gate failure -> `TIMED_OUT` alert -> `MANUAL_OPEN` with audit log
- [ ] Parking sensor failure -> offline alert -> manual occupancy reconciliation
- [ ] Payment gateway timeout -> hold expiration -> idempotent retry
- [ ] Refund request -> Finance approval -> gateway reference recorded

## 5. Physical Hardware Validation Gate (Mandatory for Unattended Lanes)
- [ ] **Boom Barrier**: Relay trigger, boom cycle time, inductive safety-loop anti-crush, and timeout recovery validated on physical lane.
- [ ] **QR Kiosk / Scanner**: Tested under sunlight, night glare, low phone brightness, and cracked screens.
- [ ] **Bay Sensors**: Ultrasonic/magnetic accuracy validated across sedans, SUVs, and motorcycles; heartbeat/offline alerts verified.
- [ ] **UPS & Fail-Safe**: Power-cut test confirms 30+ min UPS runtime and safe manual barrier operation.
*(Note: If only operator-assisted booth scanning is used in Week 1–2, unattended kiosk/barrier items may be marked `DEFERRED TO PHASE 2` with Location Manager sign-off.)*

## 6. Backup & Support Sign-Off
- [ ] Automated daily encrypted PostgreSQL `pg_dump` + WAL archiving enabled.
- [ ] Staging database restore drill passed and documented.
- [ ] L1/L2/L3 support escalation contacts distributed to all booth staff.

---

## Final Sign-Off

| Role | Name | Signature / Approval | Date |
| --- | --- | --- | --- |
| Parking Business Owner | | | |
| Location Manager | | | |
| Finance Manager | | | |
| Technical / Implementation Lead | | | |
