# PARKFLOW — Business Implementation Guide

## 1. Onboarding a New Parking Operator
1. Platform Super Admin creates a new `Organization` and assigns a `SubscriptionPlan` (`STARTER` or `ENTERPRISE`).
2. Assign a `PARKING_BUSINESS_OWNER` user to the organization.
3. The Owner/Admin creates `ParkingLocation` facilities with GPS coordinates (displayed on Leaflet maps), `ParkingFloor` levels, `ParkingZone` sections, and `ParkingSlot` inventory (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`).

## 2. Dynamic Pricing Configuration
- Configure `PricingPolicy` rules per organization and optionally per location and slot category.
- Set `base_hourly_rate`, `peak_multiplier` (e.g., 1.25x during 09:00–18:00), `weekend_multiplier` (Fri/Sat in Bangladesh), `daily_max_cap`, `grace_minutes`, and `overstay_hourly_rate`.

## 3. Gate & Walk-In Operations
- Pre-booked customers present their QR ticket (`PFQR...`) at the entry gate; the Gate Operator Console or hardware QR scanner verifies the token and transitions the reservation to `OCCUPIED`.
- Walk-in vehicles are issued an instant ticket from the Gate Console, marking the slot `OCCUPIED` immediately.
- At exit, the backend calculates any overstay fee beyond the grace period and marks the slot `VACANT`.

## 4. Financial Reconciliation & Refunds
- All SSLCommerz transactions are verified server-side via the Validation API / IPN before issuing QR tickets.
- Customers or Admins can request refunds; only `FINANCE_MANAGER` or `PARKING_BUSINESS_OWNER` can approve or reject refunds.
- Finance teams can export CSV revenue reports from the Reports & Audit module.
