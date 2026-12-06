# PARKFLOW — PostgreSQL Database Design

## 1. Core Design Principles
- **Primary Keys**: UUIDv4 (`uuid`) on all tables to prevent ID enumeration across tenants.
- **Tenant Isolation**: Mandatory `organization_id` (`UUID`, indexed, FK to `organizations.id`) on all tenant-owned tables.
- **Timestamps**: `created_at` and `updated_at` (`TIMESTAMPTZ` in UTC) on all mutable tables.
- **Concurrency & Anti-Double-Booking**:
  - PostgreSQL `btree_gist` extension enabled.
  - Exclusion constraint on `reservations` preventing overlapping `[start_time, end_time)` ranges for the same `slot_id` whenever `status IN ('HELD', 'PAYMENT_PENDING', 'RESERVED', 'OCCUPIED')`.
  - Pessimistic row-level locking (`SELECT ... FROM parking_slots WHERE id = :slot_id FOR UPDATE`) during hold/reservation creation and QR entry/exit transitions.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    subscription_plans ||--o{ organizations : "subscribes"
    organizations ||--o{ organization_memberships : "has"
    users ||--o{ organization_memberships : "belongs_to"
    users ||--o{ refresh_tokens : "owns"

    organizations ||--o{ parking_locations : "operates"
    parking_locations ||--o{ parking_floors : "contains"
    parking_floors ||--o{ parking_zones : "divides"
    parking_zones ||--o{ parking_slots : "contains"
    hardware_devices ||--o| parking_slots : "monitors"

    organizations ||--o{ pricing_policies : "defines"
    parking_locations ||--o{ pricing_policies : "overrides"

    organizations ||--o{ vehicles : "registers"
    users ||--o{ vehicles : "owns"

    parking_slots ||--o{ reservations : "booked_for"
    users ||--o{ reservations : "creates"
    vehicles ||--o{ reservations : "uses"

    reservations ||--o| qr_tickets : "issues"
    reservations ||--o{ gate_access_logs : "records"
    qr_tickets ||--o{ gate_access_logs : "scanned_in"
    hardware_devices ||--o{ gate_access_logs : "captures"

    reservations ||--o{ payments : "paid_by"
    payments ||--o{ refunds : "refunded_via"

    organizations ||--o{ hardware_devices : "deploys"
    parking_locations ||--o{ hardware_devices : "hosts"
    organizations ||--o{ notifications : "sends"
    users ||--o{ notifications : "receives"
    organizations ||--o{ audit_logs : "audits"
```

---

## 3. Entity-Relationship Specifications

### 3.1 Platform & Tenancy
- **`subscription_plans`**: `id`, `name`, `code` (unique), `monthly_price`, `max_locations`, `max_slots`, `max_devices`, `features_json` (JSONB), `is_active`
- **`organizations`**: `id`, `name`, `slug` (unique), `plan_id` (FK), `status` (`ACTIVE`, `SUSPENDED`, `TRIAL`), `timezone`, `currency` (default `BDT`), `hold_ttl_minutes`, `grace_period_minutes`, `no_show_minutes`, `settings_json` (JSONB)
- **`users`**: `id`, `email` (unique), `password_hash` (Argon2id), `full_name`, `phone`, `is_active`, `is_super_admin`
- **`organization_memberships`**: `id`, `organization_id` (FK), `user_id` (FK), `role`, `assigned_location_ids` (JSONB), `is_active` — Unique `(organization_id, user_id)`
- **`refresh_tokens`**: `id`, `user_id` (FK), `token_hash` (unique SHA-256), `family_id`, `expires_at`, `revoked_at`, `user_agent`, `ip_address`

### 3.2 Parking Topology
- **`parking_locations`**: `id`, `organization_id`, `name`, `code`, `address`, `city`, `country`, `latitude`, `longitude`, `total_capacity`, `is_active`, `operating_hours_json`
- **`parking_floors`**: `id`, `organization_id`, `location_id` (FK), `name`, `level_number`, `sort_order`, `is_active`
- **`parking_zones`**: `id`, `organization_id`, `location_id` (FK), `floor_id` (FK), `name`, `code`, `zone_type`, `is_active`
- **`parking_slots`**: `id`, `organization_id`, `location_id` (FK), `floor_id` (FK), `zone_id` (FK), `slot_number` (unique per location), `slot_type` (`STANDARD`, `COMPACT`, `LARGE_VEHICLE`, `MOTORCYCLE`, `EV_CHARGING`, `ACCESSIBLE`), `base_hourly_rate`, `occupancy_status` (`VACANT`, `OCCUPIED`, `MAINTENANCE`), `is_active`, `sensor_device_id` (FK nullable)

### 3.3 Pricing & Vehicles
- **`pricing_policies`**: `id`, `organization_id`, `location_id` (nullable for org default), `name`, `slot_type`, `base_hourly_rate`, `peak_multiplier`, `peak_start_hour`, `peak_end_hour`, `weekend_multiplier`, `daily_max_cap`, `overstay_hourly_rate`, `grace_minutes`, `is_active`, `priority`
- **`vehicles`**: `id`, `organization_id`, `user_id` (nullable for walk-ins), `license_plate`, `vehicle_type`, `make_model`, `color` — Indexed on `(organization_id, license_plate)`

### 3.4 Reservations, QR Ticketing & Gate Logs
- **`reservations`**: `id`, `organization_id`, `location_id`, `slot_id`, `customer_id`, `vehicle_id`, `booking_reference` (unique), `booking_type` (`ONLINE`, `WALK_IN`), `status` (`HELD`, `PAYMENT_PENDING`, `RESERVED`, `OCCUPIED`, `COMPLETED`, `CANCELLED`, `EXPIRED`, `NO_SHOW`), `start_time`, `end_time`, `hold_expires_at`, `actual_entry_at`, `actual_exit_at`, `estimated_amount`, `final_amount`, `overstay_amount`, `currency`, `notes`
  - **Index/Constraint**: `EXCLUDE USING gist (slot_id WITH =, tstzrange(start_time, end_time, '[)') WITH &&) WHERE (status IN ('HELD', 'PAYMENT_PENDING', 'RESERVED', 'OCCUPIED'))`
- **`qr_tickets`**: `id`, `organization_id`, `reservation_id` (unique FK), `token_hash` (unique SHA-256), `token_prefix`, `status` (`ACTIVE`, `USED_ENTRY`, `USED_EXIT`, `REVOKED`, `EXPIRED`), `valid_from`, `valid_until`, `entered_at`, `exited_at`, `revoked_at`, `revoked_reason`
- **`gate_access_logs`**: `id`, `organization_id`, `location_id`, `reservation_id` (nullable), `qr_ticket_id` (nullable), `device_id` (nullable), `operator_user_id` (nullable), `action` (`ENTRY_GRANTED`, `ENTRY_DENIED`, `EXIT_GRANTED`, `EXIT_DENIED`, `MANUAL_OPEN`), `reason`, `license_plate`, `created_at`

### 3.5 Payments & Refunds
- **`payments`**: `id`, `organization_id`, `reservation_id`, `idempotency_key` (unique), `gateway` (`SSLCOMMERZ`, `CASH`, `MANUAL`), `transaction_id` (unique), `gateway_val_id`, `amount`, `currency`, `status` (`INITIATED`, `PENDING`, `SUCCEEDED`, `FAILED`, `CANCELLED`, `REFUNDED`, `PARTIALLY_REFUNDED`), `raw_response_json`, `verified_at`
- **`refunds`**: `id`, `organization_id`, `payment_id`, `reservation_id`, `requested_by_user_id`, `approved_by_user_id`, `amount`, `reason`, `status` (`REQUESTED`, `APPROVED`, `PROCESSING`, `COMPLETED`, `REJECTED`, `FAILED`), `gateway_refund_ref`, `processed_at`

### 3.6 Hardware, Notifications & Audit
- **`hardware_devices`**: `id`, `organization_id`, `location_id`, `name`, `device_code` (unique), `device_type` (`QR_SCANNER`, `BARRIER_GATE`, `PARKING_SENSOR`, `IOT_GATEWAY`, `MQTT_BRIDGE`), `secret_hash`, `status` (`ONLINE`, `OFFLINE`, `ERROR`), `last_seen_at`, `firmware_version`, `metadata_json`
- **`notifications`**: `id`, `organization_id`, `user_id`, `title`, `message`, `category`, `is_read`, `metadata_json`, `created_at`
- **`audit_logs`**: `id`, `organization_id` (nullable for platform actions), `actor_user_id`, `action`, `resource_type`, `resource_id`, `ip_address`, `user_agent`, `details_json`, `created_at`
