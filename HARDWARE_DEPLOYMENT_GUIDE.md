# PARKFLOW — Hardware & IoT Deployment Guide

This guide covers device registration, security protocols, physical installation requirements, and **mandatory physical hardware validation** before unattended gate or sensor deployment.

---

## 1. Integration Architecture

PARKFLOW decouples core reservation/payment logic from physical hardware using `DeviceAdapterInterface` (`backend/app/services/hardware_adapter.py`):
- **HTTP Webhook / Polling (`HTTPDeviceAdapter`)**: Devices authenticate using `X-Device-Code`, `X-Device-Timestamp`, `X-Device-Nonce`, and HMAC-SHA256 `X-Device-Signature` (`timestamp.nonce.<canonical_json>`).
- **MQTT Broker (`MQTTDeviceAdapter`)**:
  - Command topic: `parkflow/{organization_id}/{location_id}/{device_code}/commands`
  - Event topic: `parkflow/{organization_id}/{location_id}/{device_code}/events`
- **State Separation Rule**: A valid QR scan **never** assumes the physical barrier opened. Barrier commands are tracked independently (`PENDING` -> `ACKNOWLEDGED` / `FAILED` / `TIMED_OUT`), and sensor signals are reconciled as device events.

---

## 2. Device Registration & Security

1. Register each device in **Hardware** (`/hardware`) or via `POST /api/v1/hardware/devices` (enforces `max_devices` subscription quota):
   - Supported types: `QR_SCANNER`, `BARRIER_GATE`, `PARKING_SENSOR`, `ULTRASONIC_SENSOR`, `MAGNETIC_SENSOR`, `IOT_GATEWAY`, `MQTT_BRIDGE`.
2. Store the returned one-time `device_secret` securely on the edge controller/gateway (PARKFLOW stores only its hash).
3. Enforce NTP time synchronization on all edge gateways (replay protection rejects stale timestamps/reused nonces).

---

## 3. QR Scanner Installation

- **Option A — Operator-Assisted (Recommended for Pilot Week 1–2)**:
  - Connect a 2D USB-HID QR/barcode scanner (or tablet/webcam) to the Gate Operator workstation running `/gate`.
  - Mount at ergonomic angle; test scanning both bright phone screens and printed paper tickets in direct sunlight and night glare.
- **Option B — Unattended Entry/Exit Kiosk**:
  - Weatherproof IP65 kiosk pedestal with heated/anti-glare glass, 2D omnidirectional imager, intercom call button, and local edge agent posting signed scans to `/api/v1/hardware/events`.

---

## 4. Barrier Gate Integration

1. **Physical Components**: Boom barrier motor, relay/controller board (dry-contact trigger or Modbus/TCP-to-MQTT bridge), **inductive safety loop** (prevents boom closing on vehicles), and manual release key.
2. **Command Flow**:
   - Backend verifies QR -> issues `OPEN_BARRIER` command -> edge controller triggers relay -> vehicle passes inductive loop -> controller sends `GATE_OPENED` / `GATE_CLOSED` acknowledgement.
3. **Timeout & Manual Fallback**:
   - If no acknowledgement arrives within the command TTL, status becomes `TIMED_OUT` and the Gate Operator UI raises an alert for physical manual override (`MANUAL_OPEN` with audit reason).

---

## 5. Parking Sensor Integration

1. **Ultrasonic Sensors** (indoor/covered garages): Ceiling-mounted above each bay; connect via RS-485/LoRaWAN to an `IOT_GATEWAY` / `MQTT_BRIDGE`.
2. **Magnetic / Radar Ground Sensors** (outdoor lots): Flush-mounted in bay center; battery-powered LoRaWAN/NB-IoT reporting `SENSOR_OCCUPIED` / `SENSOR_AVAILABLE`.
3. **Reconciliation**:
   - Assign each sensor to its `ParkingSlot` during inventory setup.
   - Monitor heartbeats; if offline past threshold, PARKFLOW triggers a `DEVICE_OFFLINE` notification.

---

## 6. Features Requiring Real Physical Hardware Validation Before Deployment

The following features are **software-implemented and simulator-tested**, and **MUST undergo live physical field validation** before unattended commercial operation:

| Feature | Current Validation Status | Required Physical Field Validation |
| --- | --- | --- |
| **Automatic Boom Barrier Opening/Closing** | Simulator & command state machine tested | Test relay latency, boom cycle time, inductive safety-loop anti-crush, and `TIMED_OUT` recovery with actual barrier hardware |
| **Unattended Kiosk QR Scanning** | Web camera & API scanner simulation tested | Test 2D imager read rate across cracked screens, low brightness, rain/glare, and offline kiosk retry |
| **Ultrasonic / Magnetic Bay Sensors** | Software event ingestion & reconciliation tested | Verify false-positive/false-negative rates with SUVs, motorcycles, adjacent bay interference, and battery/heartbeat intervals |
| **MQTT Broker TLS & Edge Gateway Auth** | `MQTTDeviceAdapter` & HMAC replay protection tested | Load-test physical IoT gateway reconnection, TLS client certs, and QoS 1 message delivery over site Wi-Fi/4G |
| **Power Loss & Fail-Safe Behavior** | Software offline SOP documented | Test UPS runtime and verify barrier fail-safe state (manual key/free-exit mode) during power cut |
