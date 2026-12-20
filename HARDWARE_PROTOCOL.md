# PARKFLOW — Hardware & IoT Integration Protocol

## 1. Overview
PARKFLOW decouples **reservation/access authorization** from **physical hardware execution** via `DeviceAdapterInterface` (`HTTPDeviceAdapter` and `MQTTDeviceAdapter`), `hardware_commands`, and `hardware_events`.

Supported device types:
- `QR_SCANNER`
- `BARRIER_GATE`
- `ULTRASONIC_SENSOR`
- `MAGNETIC_SENSOR`
- `PARKING_SENSOR`
- `IOT_GATEWAY`
- `MQTT_BRIDGE`

---

## 2. Authentication & Replay Protection
Every hardware request must include:
- `X-Device-Code`: Unique registered device identifier (e.g., `DEV-GUL-QR-01`)
- `X-Device-Token`: Raw secret issued once during device registration (verified against `secret_hash`)
- `X-Device-Nonce`: Unique per-request UUID/nonce (persisted in `hardware_events`; duplicate nonces return `409 Conflict`)
- `X-Device-Timestamp`: UTC ISO-8601 timestamp (requests older than ±300 seconds return `401 Unauthorized`)

---

## 3. Command & Event Lifecycle
1. **QR Scan (`POST /api/v1/hardware/gate-scan`)**:
   - Validates QR ticket and reservation state atomically.
   - If authorized, creates a `HardwareCommand` (`OPEN_BARRIER`) in `PENDING` state with a 30s TTL and returns `command_id`.
2. **Gate Acknowledgment (`POST /api/v1/hardware/commands/{command_id}/ack`)**:
   - Physical barrier controller reports `{"success": true}` (`ACKNOWLEDGED`) or `{"success": false, "error_message": "..."}` (`FAILED`).
   - Unacknowledged commands past `expires_at` transition to `TIMED_OUT` via `POST /api/v1/hardware/commands/expire-timeouts`.
3. **Sensor Reconciliation (`POST /api/v1/hardware/sensor-event`)**:
   - Updates `parking_slots.occupancy_status` (`OCCUPIED` / `VACANT`) and reconciles against active reservations without mutating booking state.
   - Mismatches (`MISMATCH_UNBOOKED_OCCUPANCY`, `MISMATCH_EARLY_VACANCY`) emit `SENSOR_MISMATCH` notifications.
4. **Manual Fallback**:
   - If hardware is `OFFLINE`, `FAILED`, or `TIMED_OUT`, Gate Operators use `POST /api/v1/reservations/gate/manual-open` from the Gate Operator Console with mandatory reason & audit logging.

---

## 4. MQTT Topic Convention
- **Commands (Server -> Device)**: `parkflow/{organization_id}/{location_id}/{device_code}/commands`
- **Events (Device -> Server)**: `parkflow/{organization_id}/{location_id}/{device_code}/events`

---

## 5. Local Simulator Usage
```bash
cd hardware_simulator
python simulator.py heartbeat
python simulator.py arrival --slot-id <SLOT_UUID>
python simulator.py scan --direction ENTRY --qr <PFQR_PAYLOAD> --auto-ack
python simulator.py departure --slot-id <SLOT_UUID>
python simulator.py disconnect
python simulator.py full-flow --slot-id <SLOT_UUID> --qr <PFQR_PAYLOAD>
```

