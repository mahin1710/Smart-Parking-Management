# PARKFLOW — Role-Based User Training Guide

This guide provides step-by-step operational training for all **8 PARKFLOW user roles**.

---

## 1. Platform Super Admin (`PLATFORM_SUPER_ADMIN`)
- **Primary Workspace**: **Admin -> Platform Subscriptions** (`/admin`)
- **Key Tasks**:
  1. Review newly onboarded businesses (`verification_status = PENDING`) and verify or reject after checking legal/tax documents.
  2. Create and tune configurable subscription plans (`STARTER`, `BUSINESS`, `ENTERPRISE`, or custom pilot plans).
  3. Monitor platform MRR, active/trial/expired tenants, and resource usage without ever deleting tenant data.

## 2. Parking Business Owner (`PARKING_BUSINESS_OWNER`) & Organization Admin (`ORGANIZATION_ADMIN`)
- **Primary Workspace**: **Admin** (`/admin`), **Analytics** (`/analytics`)
- **Key Tasks**:
  1. Complete **Business Profile & Verification** details (`legal_name`, `registration_number`, `tax_id`, address, contact).
  2. Invite staff (`Admin -> Business & Team`) and assign exact roles and location scopes.
  3. Manage **Subscription & Billing**: monitor Location/Slot/Staff/Device quota bars, activate trials, renew cycles, upgrade/downgrade plans, and download/review invoices.

## 3. Location Manager (`LOCATION_MANAGER`)
- **Primary Workspace**: **Inventory** (`/inventory`), **Dashboard** (`/`)
- **Key Tasks**:
  1. Configure parking locations, floors, zones, and slots (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`).
  2. Set pricing policies (hourly, daily, weekend, peak-hour, EV, overtime, grace periods).
  3. Monitor live color-coded slot map: **Green** (Available), **Yellow** (Reserved), **Blue** (Temporarily Held), **Red** (Occupied), **Gray** (Inactive/Maintenance).
  4. Disable damaged bays (`MAINTENANCE`) and inspect slot history.

## 4. Finance Manager (`FINANCE_MANAGER`)
- **Primary Workspace**: **Finance** (`/finance`)
- **Key Tasks**:
  1. Track daily/monthly revenue, successful vs. failed transactions, location-wise breakdown, and payment methods (`SSLCOMMERZ`, `CASH`, `MANUAL`).
  2. Perform daily settlement reconciliation against SSLCommerz reports and booth cash totals.
  3. Review and approve/reject refund requests with gateway reference tracking.

## 5. Gate Operator (`GATE_OPERATOR`)
- **Primary Workspace**: **Gate Operations** (`/gate`)
- **Key Tasks**:
  1. **Entry**: Scan customer QR ticket (USB scanner or camera) -> verify booking, plate number, and green `ENTRY_GRANTED` status before raising barrier.
  2. **Exit**: Scan QR ticket -> check if `additional_charge_due > 0` (overstay) -> collect payment -> confirm `EXIT_GRANTED`.
  3. **Exceptions**: Reject invalid/duplicate tickets; use **Manual Open** only for hardware/emergency exceptions with a mandatory audit reason.

## 6. Security Staff (`SECURITY_STAFF`)
- **Primary Workspace**: **Dashboard** (`/`), **Hardware** (`/hardware`)
- **Key Tasks**:
  1. Monitor real-time lot occupancy and sensor alerts (`OCCUPIED` vs. `RESERVED` mismatches).
  2. Patrol bays with sensor offline alerts and report physical incidents or unauthorized parking.

## 7. Customer (`CUSTOMER`)
- **Primary Workspace**: **Discover & Book** (`/book`), **My Bookings** (`/bookings`)
- **Key Tasks**:
  1. Search parking locations -> pick entry/exit date & time and vehicle category -> select an available slot.
  2. Enter vehicle registration plate -> review itemized pricing -> pay securely via SSLCommerz.
  3. Access QR ticket in **My Bookings** (or email), print or save screenshot before arriving, and scan at entry and exit.
  4. Cancel eligible bookings before entry or request refunds if applicable.
