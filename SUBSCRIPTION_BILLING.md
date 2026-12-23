# PARKFLOW — Commercial SaaS Onboarding, Subscription Lifecycle & Billing Rules

This document describes PARKFLOW's multi-tenant business onboarding, configurable subscription plans, quota enforcement, invoice generation, and billing lifecycle.

## 1. Business Onboarding & Verification

1. **Self-Serve Business Registration (`POST /api/v1/organizations/onboard`)**:
   - Creates a new `Organization` tenant, a `PARKING_BUSINESS_OWNER` user + `OrganizationMembership`, an initial `Subscription` (14-day free trial by default if `trial_days > 0`), and an initial `SubscriptionInvoice`.
   - New organizations start with `verification_status = PENDING`.
2. **Business Profile (`PATCH /api/v1/organizations/current`)**:
   - Tenants can maintain `legal_name`, `registration_number`, `tax_id`, `contact_email`, `contact_phone`, `address`, `city`, and `country`.
3. **Platform Verification (`PATCH /api/v1/organizations/{org_id}/verification`)**:
   - Restricted to `PLATFORM_SUPER_ADMIN`.
   - Transitions `verification_status` between `PENDING`, `VERIFIED`, and `REJECTED`, recording `verified_at`, `verification_notes`, and an audit log entry.

## 2. Configurable Subscription Plans

Plans are stored in `subscription_plans` and managed dynamically by `PLATFORM_SUPER_ADMIN` (`GET /organizations/plans`, `POST /organizations/plans`, `PATCH /organizations/plans/{plan_id}`).

Initial configurable example tiers (not fixed commercial pricing):

| Plan Code | Monthly Price (BDT) | Max Locations | Max Slots | Max Staff | Max Devices | Trial Days | Key Features |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `STARTER` | 2,900.00 | 1 | 50 | 3 | 4 | 14 | Basic reporting, SSLCommerz, WebSockets |
| `BUSINESS` | 7,900.00 | 5 | 500 | 20 | 25 | 14 | Advanced reporting, QR ticket management |
| `ENTERPRISE` | 19,900.00 | 25* | 5,000* | 100* | 200* | 14 | Advanced analytics, hardware integrations, priority support, custom limits |

\* Enterprise tenants can also have per-subscription overrides in `subscriptions.custom_limits_json`.

## 3. Subscription Lifecycle & State Transitions

- **`TRIAL`**: Created during onboarding when `start_trial=true` and `plan.trial_days > 0`. Generates a zero-amount `PAID` trial invoice.
- **`ACTIVE`**: Triggered via `POST /api/v1/organizations/current/subscription/activate` or `POST /api/v1/organizations/current/subscription/renew` (`months` 1–24). Sets a 30-day billing period per month and issues a `PAID` `SubscriptionInvoice`.
- **Plan Upgrades & Downgrades (`POST /api/v1/organizations/current/subscription/change-plan`)**:
  - **Upgrade**: When `new_plan.monthly_price > old_plan.monthly_price`, an upgrade invoice for the price delta is generated and marked `PAID`.
  - **Downgrade**: Updates the active plan immediately without deleting any existing tenant data.
- **`EXPIRED` / `CANCELLED`**:
  - Subscriptions automatically transition to `EXPIRED` when `current_period_end < now` during quota checks, or manually via `POST /api/v1/organizations/{org_id}/subscription/expire` (`PLATFORM_SUPER_ADMIN`).

## 4. Backend Quota Enforcement & Data Preservation Guarantee

`app.services.subscription_service.enforce_subscription_quota(db, org_id, resource_type)` is enforced on:
- `POST /api/v1/parking/locations` (`locations`)
- `POST /api/v1/parking/slots` (`slots`)
- `POST /api/v1/organizations/users` (`staff` — non-`CUSTOMER` roles)
- `POST /api/v1/hardware/devices` (`devices`)

**Strict Data Preservation Rule**:
- Downgrading a plan, reaching a quota limit, or having a subscription expire **never** deletes existing locations, floors, zones, slots, staff accounts, devices, reservations, or financial records.
- Existing resources remain readable and operational; only *creating new* resources beyond the plan quota (or while `EXPIRED` / `CANCELLED` / `SUSPENDED`) is blocked with HTTP `403` (`SUBSCRIPTION_QUOTA_EXCEEDED` or `SUBSCRIPTION_INACTIVE`).

## 5. Invoices, Payment History & Platform Overview

- **Tenant Billing Summary (`GET /api/v1/organizations/current/subscription`)**: Returns organization profile, current plan, subscription status/period, live usage vs. limits, and `SubscriptionInvoice` history.
- **Tenant Invoices (`GET /api/v1/organizations/current/invoices`)**: Returns chronological billing invoices (`invoice_number`, `amount`, `currency`, `status`, `gateway_ref`, `paid_at`).
- **Platform Subscription Dashboard (`GET /api/v1/organizations/platform/subscriptions`)**: `PLATFORM_SUPER_ADMIN` overview of all organizations, verification counts, active/trial/expired counts, estimated MRR, and per-tenant usage.
