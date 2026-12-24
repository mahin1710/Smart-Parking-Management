# PARKFLOW — Commercial Business Pilot Plan & Implementation Assessment

**Prepared By**: Business Implementation Consultancy  
**Target Audience**: Parking Business Owners, Organization Admins, Location Managers, Finance Managers, Technical Leads  
**Platform Version**: PARKFLOW SaaS (FastAPI + PostgreSQL + Redis + React/TypeScript)

---

## Executive Readiness Assessment

PARKFLOW's software core is **ready for controlled commercial pilot deployment** with real users in software-assisted mode (web booking, SSLCommerz sandbox/live checkout, cryptographically signed QR tickets, Gate Operator scanner UI, real-time WebSocket dashboards, multi-tenant RBAC, and SaaS subscription/quota enforcement).

However, **physical field hardware integration is NOT yet field-validated**:
- QR scanners, automatic barrier gates, and ultrasonic/magnetic parking sensors currently have verified **software adapters** (`HTTPDeviceAdapter` with HMAC-SHA256 signing and `MQTTDeviceAdapter`) and a **local hardware simulator**, but **have not been tested against physical barrier controllers, RS-485/relay boards, Wiegand/USB-HID/serial QR kiosks, or physical IoT gateways**.
- **SSLCommerz live merchant credentials** (`SSLCOMMERZ_SANDBOX=false`, `SSLCOMMERZ_MOCK_MODE=false`) must be validated with a real BDT 10–50 live transaction and IPN callback before collecting real customer funds.

---

## 1. Business Requirements Checklist

Before onboarding a pilot parking operator, confirm the following commercial and operational prerequisites:

- [ ] **Legal & Tax Identity**: Business legal name, trade license / registration number, TIN/VAT ID, billing contact email, and phone number.
- [ ] **Business Verification**: Platform Super Admin verifies the organization (`PATCH /api/v1/organizations/{org_id}/verification` -> `VERIFIED`).
- [ ] **Subscription Tier Selection**:
  - `STARTER`: 1 location, 50 slots, 3 staff accounts, basic reporting (14-day trial available).
  - `BUSINESS`: 5 locations, 500 slots, 20 staff accounts, advanced reporting, QR ticket management.
  - `ENTERPRISE`: Custom location/slot/staff/device limits, hardware integrations, advanced analytics, priority support.
- [ ] **Operating Rules Configured** (`Organization` & `ParkingLocation` settings):
  - Timezone (e.g., `Asia/Dhaka`) and currency (default `BDT`).
  - Temporary slot hold TTL (`hold_ttl_minutes`, default `10` min).
  - Entry/exit grace period (`grace_period_minutes`, default `15` min).
  - No-show release window (`no_show_minutes`, default `60` min).
  - Cancellation & refund policy rules (full/partial/cutoff window).
- [ ] **Pricing Policies**: Hourly, daily, peak-hour, weekend, vehicle-category (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`), EV charging fees, overtime rates, taxes, and service fees.
- [ ] **Merchant Payment Account**: Approved SSLCommerz Store ID, Store Password, and public HTTPS callback domain.

---

## 2. Parking Location Onboarding

1. **Self-Serve or Admin Registration**:
   - Operator registers via `POST /api/v1/organizations/onboard` (or Login page **Business** tab) to create the `Organization`, `PARKING_BUSINESS_OWNER` user, initial `Subscription` (`TRIAL`), and initial `SubscriptionInvoice`.
2. **Complete Business Profile**:
   - Owner/Org Admin fills legal name, registration number, tax ID, address, city, and contact info via **Admin -> Business & Team** (`PATCH /api/v1/organizations/current`).
3. **Create Pilot Location(s)** (`POST /api/v1/parking/locations`):
   - Define location name, unique location code (e.g., `DHK-GUL-01`), full street address, city, GPS coordinates (for customer map discovery), operating hours, and active status.
   - Verify quota compliance against subscription limits (`max_locations`).

---

## 3. Parking Slot Mapping

Map the physical facility in **Parking Inventory** before opening bookings:

1. **Floors** (`POST /api/v1/parking/floors`): Create each level (e.g., `B1` = `-1`, `Ground` = `0`, `Level 1` = `1`).
2. **Zones** (`POST /api/v1/parking/zones`): Group bays by wing, EV bay, VIP section, or motorcycle area (e.g., `ZA`, `EV-1`, `MC-1`).
3. **Slots** (`POST /api/v1/parking/slots`):
   - Assign unique `slot_number` per location (e.g., `A-01`, `EV-01`).
   - Assign category (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`).
   - Link pricing policy and optional `HardwareDevice` sensor ID.
4. **Physical Labeling Verification**:
   - Walk the lot with the printed slot map to verify every physical painted bay number matches the PARKFLOW `slot_number`, category, and floor/zone.
   - Mark any bays under maintenance as `MAINTENANCE` / inactive so customers cannot book them.

---

## 4. Employee Training

Every staff member receives role-scoped credentials (`POST /api/v1/organizations/users`, enforcing `max_staff` quota) and completes hands-on training in the staging environment using [USER_TRAINING_GUIDE.md](file:///c:/Users/mahed/Desktop/Paking%20Management/USER_TRAINING_GUIDE.md):

| Role | Primary Responsibilities | Required Training |
| --- | --- | --- |
| `PARKING_BUSINESS_OWNER` / `ORGANIZATION_ADMIN` | Business profile, subscription & billing, staff RBAC, multi-location oversight | 2-hour admin & billing workshop |
| `LOCATION_MANAGER` | Floors, zones, slots, pricing policies, live occupancy, manual overrides | 2-hour inventory & exception workshop |
| `FINANCE_MANAGER` | Revenue dashboards, transaction logs, SSLCommerz reconciliation, refund approvals | 1.5-hour finance & refund workshop |
| `GATE_OPERATOR` | Entry/exit QR scanning, overstay fee collection, manual gate open with audit reason | 2-hour live lane simulation drill |
| `SECURITY_STAFF` | Occupancy monitoring, sensor discrepancy checks, incident reporting | 1-hour monitoring & escalation drill |

---

## 5. Customer Onboarding

1. **Public Discovery**: Customers browse available locations, slots, and pricing without prior admin setup, or sign up via the **Customer** tab on `/login` (`POST /api/v1/auth/register`).
2. **Pilot Launch Communications**:
   - Place QR signage at facility entrances linking to the customer booking portal.
   - Publish clear instructions: *"Book -> Pay via SSLCommerz -> Save QR Ticket -> Scan at Entry & Exit"*.
   - Provide printed 1-page quick-start flyers for first-time walk-in or app customers during Week 1.

---

## 6. Payment Gateway Configuration (SSLCommerz)

1. **Production Environment Variables** (`backend/.env` / deployment secrets):
   - `APP_ENV=production`, `DEBUG=false`
   - `SSLCOMMERZ_SANDBOX=false`
   - `SSLCOMMERZ_MOCK_MODE=false`
   - `SSLCOMMERZ_STORE_ID=<live_store_id>`
   - `SSLCOMMERZ_STORE_PASSWD=<live_store_password>`
   - `PAYMENT_CALLBACK_BASE_URL=https://<api-domain>/api/v1/payments/sslcommerz`
   - `FRONTEND_BASE_URL=https://<app-domain>`
2. **SSLCommerz Merchant Portal Setup**:
   - Whitelist server egress IP (if required) and configure IPN URL to `https://<api-domain>/api/v1/payments/sslcommerz/ipn`.
   - Verify success/fail/cancel redirects resolve cleanly through Nginx/TLS.
3. **Security Rule**: Frontend success redirects never mark a booking paid; PARKFLOW always verifies the transaction server-side with SSLCommerz validation API (`val_id`) before issuing the QR ticket.

---

## 7–9. Hardware Installation Summary

Detailed wiring, protocol, and physical validation steps are documented in [HARDWARE_DEPLOYMENT_GUIDE.md](file:///c:/Users/mahed/Desktop/Paking%20Management/HARDWARE_DEPLOYMENT_GUIDE.md). Key pilot rule:
- **Week 1–2 Pilot**: Run **software-assisted gate operation** (Gate Operator tablet/PC + USB/camera QR scanner + manual or button-triggered barrier) while validating physical barrier/sensor hardware in parallel on one test lane.

---

## 10. Internet Connectivity Requirements

| Component | Minimum Requirement | Recommended Pilot Setup |
| --- | --- | --- |
| Gate Booth / Kiosk | 10 Mbps symmetrical broadband, < 50 ms latency | Primary fiber ISP + automatic **4G/LTE router failover** |
| Local Power | 30-min runtime for router + gate PC + scanner | Online UPS (1 kVA minimum per booth) |
| Real-Time Updates | Persistent WSS (`wss://<domain>/api/v1/ws/...`) | Automatic WebSocket reconnect with **API polling fallback** |
| Server Hosting | 99.9% uptime VPS/cloud with TLS 1.2+ | Nginx reverse proxy + Docker Compose health checks |

---

## 11. Offline Operation Procedures

If both primary fiber and 4G/LTE backup fail at a gate booth, follow **Section 3 of [OPERATIONAL_SOP.md](file:///c:/Users/mahed/Desktop/Paking%20Management/OPERATIONAL_SOP.md)**:
- Switch to the **Paper/Local Offline Gate Ledger** (record plate number, reservation/QR reference, entry/exit timestamp, cash collected).
- Operate physical barrier via manual key/push-button override.
- Reconcile and log all offline entries/exits in PARKFLOW (`MANUAL_OPEN` / walk-in / cash payment) within **30 minutes** of connectivity restoration.

---

## 12. Customer Support Process

| Tier | Handler | Scope | Target SLA |
| --- | --- | --- | --- |
| **L1 — Frontline** | Gate Operator / Security Staff | QR scan issues, late arrivals, gate entry/exit help | Immediate (< 2 min at lane) |
| **L2 — Operations & Finance** | Location Manager / Finance Manager | Overstay disputes, refund approvals, double-charge checks | < 2 business hours |
| **L3 — Technical / Platform** | Organization Admin / PARKFLOW Support | Payment gateway callback errors, hardware offline, system bugs | < 30 min (P1) / < 4 hours (P2) |

---

## 13. Financial Reconciliation

1. **Daily Shift Close** (Finance Manager):
   - Open **Finance** dashboard (`GET /api/v1/payments/finance/summary`) and **Reconciliation** view (`GET /api/v1/payments/reconciliation`).
   - Compare PARKFLOW `SUCCEEDED` payment totals by method (`SSLCOMMERZ`, `CASH`, `MANUAL`) against:
     - SSLCommerz Merchant Portal daily settlement report.
     - Physical cash drawer count from Gate Operators.
2. **Refund Auditing**:
   - Every refund requires `REQUESTED` -> `APPROVED` -> `COMPLETED` workflow with gateway reference recorded; duplicate refunds are blocked on the backend.
3. **SaaS Subscription Billing**:
   - Review `SubscriptionInvoice` history in **Admin -> Subscription & Billing** monthly.

---

## 14. Data Backup Policy

- **PostgreSQL Database** (Primary system of record):
  - **Automated Daily Full Backup**: `pg_dump -Fc` encrypted with AES-256 and uploaded to off-site object storage (30-day daily retention, 12-month monthly retention).
  - **Hourly Incremental / WAL Archiving**: Target RPO <= 1 hour, RTO <= 2 hours.
- **Redis**: RDB snapshots every 15 minutes + AOF enabled (note: Redis is used for Pub/Sub and ephemeral rate-limit/cache state; PostgreSQL holds all durable bookings and ledger records).
- **Restore Verification**: Perform a mandatory **staging restore drill** prior to pilot go-live and monthly thereafter.

---

## 15. Incident Response

| Severity | Examples | Immediate Action | Escalation & Target Resolution |
| --- | --- | --- | --- |
| **P1 — Critical** | System/DB down, all gates blocked, SSLCommerz IPN failing | Enable Offline Gate SOP; check `/api/v1/health/ready` & Docker logs | Page L3 Engineering immediately; resolve/mitigate < 30 min |
| **P2 — High** | Single lane scanner/barrier offline, WebSocket disconnected | Switch lane to camera/manual entry; verify polling fallback | Location Manager + L3; resolve < 2 hours |
| **P3 — Medium** | Single sensor stuck `OCCUPIED`, delayed email notification | Reconcile sensor manually; check notification retry queue | Location Manager; resolve < 1 business day |
| **P4 — Low** | UI display issue, report export formatting | Log ticket with screenshot and timestamp | Next scheduled maintenance release |

---

## 16. 4-Week Pilot Rollout Schedule

- **Week 1 — Setup & Dry Run**: Provision production server, SSLCommerz sandbox/live verification, org/location/slot mapping, staff training, and full execution of the 13 SOP test scenarios in staging.
- **Week 2 — Controlled Soft Launch**: Open 1 pilot location (20–50% of slots) to invited customers + walk-ins with Gate Operator tablet/USB scanner; run daily financial reconciliation.
- **Week 3 — Full Location + Parallel Hardware Test**: Open 100% of pilot slots; connect 1 physical barrier gate + 1 sensor lane in parallel shadow mode.
- **Week 4 — Acceptance & Sign-Off**: Complete [PRODUCTION_ACCEPTANCE_CHECKLIST.md](file:///c:/Users/mahed/Desktop/Paking%20Management/PRODUCTION_ACCEPTANCE_CHECKLIST.md), run backup restore drill, and sign off commercial expansion.
