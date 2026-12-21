# PARKFLOW — Business Implementation Guide (Pilot Onboarding)

## 1. Business Onboarding & Organization Setup
1. **Platform Super Admin** (`superadmin@parkflow.io`) creates the tenant organization and assigns a Subscription Plan (`Starter`, `Growth`, `Enterprise`).
2. **Parking Business Owner** signs in, reviews organization settings (`timezone`, `currency` default `BDT`, `hold_ttl_minutes`, `grace_period_minutes`, `no_show_minutes`), and configures `settings_json` policies:
   - `free_cancellation_minutes_before` (e.g. `60`) & `late_cancellation_refund_pct` (e.g. `50`)
   - `ev_charging_fee_per_hour`, `service_fee_pct`, `tax_rate_pct`

## 2. Location, Floor, Zone & Slot Configuration
1. Navigate to **Locations & Interactive Slot Grid** (`/locations`).
2. Click **Add Location**, enter name, unique code, address, map coordinates, total capacity, and operating hours.
3. Add **Floors** (e.g. Ground, Level 1), **Zones** (e.g. Zone A, EV Zone), and **Parking Slots** with category (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`), hourly rate, and optional pricing policy.
4. Use the 5-color grid (**Green** Available, **Yellow** Reserved, **Blue** Held, **Red** Occupied, **Gray** Inactive) to monitor or disable slots.

## 3. Pricing Configuration
1. Create location-specific or organization-wide `PricingPolicy` rules (`base_hourly_rate`, `peak_multiplier`, `peak_start_hour`/`peak_end_hour` in org timezone, `weekend_multiplier`, `daily_max_cap`, `overstay_hourly_rate`, `grace_minutes`).
2. Verify quotes using `POST /api/v1/parking/quote` (returns itemized breakdown including EV fees, service fees, and tax/VAT).

## 4. Employee & Role Setup
Invite staff under **Admin / RBAC** (`/admin`) with least-privilege roles:
- **Organization Admin**: Topology, pricing, and staff management.
- **Location Manager**: Assigned `location_id` operations.
- **Finance Manager**: Revenue dashboards, reconciliation, and refund approvals.
- **Gate Operator**: QR entry/exit verification, walk-ins, and audited manual overrides.
- **Security Staff**: Read-only occupancy, gate logs, and audit logs.

## 5. Customer Booking & Gate Operation Flow
1. **Customer** discovers a location on the map (`/book`), picks entry/exit date-times, filters by floor/zone/category, registers vehicle plate, reviews itemized summary, and pays via SSLCommerz.
2. Upon server-side verification, the customer receives a printable **QR Ticket** (`/reservations`).
3. **Gate Operator** (`/gate`) scans the QR code at entry (single-use atomic transition) and again at exit (calculates overstay fee, confirms settlement if due, and releases the slot).

## 6. Hardware Deployment & Payment Gateway Setup
- **Hardware**: Register devices under **Hardware & IoT** (`/hardware`), copy the one-time `device_secret`, and configure devices per [HARDWARE_PROTOCOL.md](HARDWARE_PROTOCOL.md). Test locally with `hardware_simulator/simulator.py`.
- **SSLCommerz**: Set live/sandbox `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWD`, `SSLCOMMERZ_MOCK_MODE=false`, and register `/api/v1/payments/sslcommerz/ipn` in the SSLCommerz merchant portal.

## 7. Backup & Recovery
Schedule daily automated `pg_dump` backups (see [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)) and verify restoration quarterly.
