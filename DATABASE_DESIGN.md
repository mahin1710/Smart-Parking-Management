# PARKFLOW — PostgreSQL Database Design

## 1. Core Design Principles
- **Primary Keys**: UUIDv4 (`uuid`) on all tables to prevent enumeration.
- **Tenant Isolation**: `organization_id` (`UUID`, indexed, FK to `organizations.id`) on all tenant-owned tables.
- **Timestamps**: `created_at` and `updated_at` (`TIMESTAMPTZ` in UTC) on all mutable tables.
- **Concurrency & Anti-Double-Booking**:
  - `btree_gist` PostgreSQL extension enabled.
  - Partial unique index / exclusion constraint on `reservations` for overlapping `[start_time, end_time)` on the same `slot_id` when status is in `('HELD', 'PAYMENT_PENDING', 'RESERVED', 'OCCUPIED')`.
  - Pessimistic row-level locking (`SELECT ... FROM parking_slots WHERE id = :slot_id FOR UPDATE`) during hold/reservation creation.

---

## 2. Entity-Relationship Overview

### Platform & Tenancy
- `subscription_plans`: `id`, `name`, `code`, `monthly_price`, `max_locations`, `max_slots`, `max_devices`, `features_json`, `is_active`
- `organizations`: `id`, `name`, `slug`, `plan_id`, `status` (`ACTIVE`, `SUSPENDED`, `TRIAL`), `timezone`, `currency`, `hold_ttl_minutes`, `grace_period_minutes`, `no_show_minutes`, `settings_json`
- `users`: `id`, `email` (unique), `password_hash` (Argon2id), `full_name`, `phone`, `is_active`, `is_super_admin`
- `organization_memberships`: `id`, `organization_id`, `user_id`, `role`, `assigned_location_ids` (JSONB/ARRAY), `is_active`
- `refresh_tokens`: `id`, `user_id`, `token_hash`, `family_id`, `expires_at`, `revoked_at`, `user_agent`, `ip_address`

### Parking Topology
- `parking_locations`: `id`, `organization_id`, `name`, `code`, `address`, `city`, `country`, `latitude`, `longitude`, `total_capacity`, `is_active`, `operating_hours_json`
- `parking_floors`: `id`, `organization_id`, `location_id`, `name`, `level_number`, `sort_order`, `is_active`
- `parking_zones`: `id`, `organization_id`, `location_id`, `floor_id`, `name`, `code`, `zone_type`, `is_active`
- `parking_slots`: `id`, `organization_id`, `location_id`, `floor_id`, `zone_id`, `slot_number` (unique per location), `slot_type` (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`), `base_hourly_rate`, `occupancy_status` (`VACANT`, `OCCUPIED`, `MAINTENANCE`), `is_active`, `sensor_device_id`

### Pricing
- `pricing_policies`: `id`, `organization_id`, `location_id` (nullable for org default), `name`, `slot_type`, `base_hourly_rate`, `peak_multiplier`, `peak_start_hour`, `peak_end_hour`, `weekend_multiplier`, `daily_max_cap`, `overstay_hourly_rate`, `grace_minutes`, `is_active`, `priority`

### Customers & Vehicles
- `vehicles`: `id`, `organization_id`, `user_id` (nullable for walk-ins), `license_plate`, `vehicle_type`, `make_model`, `color`

### Reservations & QR Ticketing
- `reservations`: `id`, `organization_id`, `location_id`, `slot_id`, `customer_id`, `vehicle_id`, `booking_reference` (unique), `booking_type` (`ONLINE`, `WALK_IN`), `status` (`HELD`, `PAYMENT_PENDING`, `RESERVED`, `OCCUPIED`, `COMPLETED`, `CANCELLED`, `EXPIRED`, `NO_SHOW`), `start_time`, `end_time`, `hold_expires_at`, `actual_entry_at`, `actual_exit_at`, `estimated_amount`, `final_amount`, `overstay_amount`, `currency`, `notes`
- `qr_tickets`: `id`, `organization_id`, `reservation_id`, `token_hash` (SHA-256 of cryptographic token), `token_prefix` (for display/lookup), `status` (`ACTIVE`, `USED_ENTRY`, `USED_EXIT`, `REVOKED`, `EXPIRED`), `valid_from`, `valid_until`, `entered_at`, `exited_at`, `revoked_at`, `revoked_reason`
- `gate_access_logs`: `id`, `organization_id`, `location_id`, `reservation_id`, `qr_ticket_id`, `device_id`, `operator_user_id`, `action` (`ENTRY_GRANTED`, `ENTRY_DENIED`, `EXIT_GRANTED`, `EXIT_DENIED`, `MANUAL_OPEN`), `reason`, `license_plate`, `created_at`

### Payments & Refunds
- `payments`: `id`, `organization_id`, `reservation_id`, `idempotency_key` (unique), `gateway` (`SSLCOMMERZ`, `CASH`, `MANUAL`), `transaction_id` (unique), `gateway_val_id`, `amount`, `currency`, `status` (`INITIATED`, `PENDING`, `SUCCEEDED`, `FAILED`, `CANCELLED`, `REFUNDED`, `PARTIALLY_REFUNDED`), `raw_response_json`, `verified_at`
- `refunds`: `id`, `organization_id`, `payment_id`, `reservation_id`, `requested_by_user_id`, `approved_by_user_id`, `amount`, `reason`, `status` (`REQUESTED`, `APPROVED`, `PROCESSING`, `COMPLETED`, `REJECTED`, `FAILED`), `gateway_refund_ref`, `processed_at`

### Hardware, Notifications & Audit
- `hardware_devices`: `id`, `organization_id`, `location_id`, `name`, `device_code` (unique), `device_type`, `secret_hash`, `status` (`ONLINE`, `OFFLINE`, `ERROR`), `last_seen_at`, `firmware_version`, `metadata_json`
- `notifications`: `id`, `organization_id`, `user_id`, `title`, `message`, `category`, `is_read`, `metadata_json`, `created_at`
- `audit_logs`: `id`, `organization_id` (nullable for platform actions), `actor_user_id`, `action`, `resource_type`, `resource_id`, `ip_address`, `user_agent`, `details_json`, `created_at`
