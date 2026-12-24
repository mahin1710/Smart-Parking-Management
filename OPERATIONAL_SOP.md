# PARKFLOW — Operational Standard Operating Procedures (SOP) & Test Scenarios

This document defines daily gate/finance/security operating procedures, offline contingency protocols, and **13 mandatory pilot test scenarios** that must be executed and signed off prior to go-live.

---

## 1. Daily Shift Checklists

### Opening Shift (Location Manager / Gate Operator)
1. Verify internet connectivity (primary + 4G/LTE failover) and UPS battery status.
2. Log in to PARKFLOW (`/login`) with individual operator credentials (never share accounts).
3. Open **Gate Operations** (`/gate`) and verify WebSocket live indicator is connected.
4. Check **Hardware** (`/hardware`) for any `OFFLINE` devices or unacknowledged alerts.
5. Physically inspect entry/exit lanes, QR signage, and manual barrier release keys.

### Closing Shift (Gate Operator / Finance Manager)
1. Verify all departed vehicles have `COMPLETED` exit records (no orphan `OCCUPIED` sessions).
2. Reconcile any offline manual gate entries made during connectivity drops.
3. Match physical cash collected (walk-ins / overstay cash) against PARKFLOW `CASH` payment totals.
4. Review **Finance -> Reconciliation** and flag any `PENDING` or `FAILED` transactions.

---

## 2. Offline Operation Procedures (Internet / Server Outage)

When internet connectivity is completely lost at a gate booth:
1. **Do NOT trap vehicles or block paying customers.**
2. **Entry Handling**:
   - Ask pre-booked customers to show their **PARKFLOW QR Ticket** screenshot/email (verify booking date/time visually on their phone).
   - Record entry in the **Offline Gate Ledger** (Date, Time, License Plate, Booking Ref or "Walk-In", Bay Assigned).
   - Open barrier manually using the physical push-button/key override.
3. **Exit Handling**:
   - Check Offline Ledger or customer receipt for entry time.
   - If pre-paid with no overstay, release vehicle. If walk-in or overstay, collect standard hourly cash fee and issue a pre-numbered paper receipt.
4. **Recovery (Within 30 Minutes of Reconnection)**:
   - Enter all offline walk-in/manual entries and cash payments into PARKFLOW (`POST /api/v1/gates/manual-open` or walk-in booking) with note `"OFFLINE_OUTAGE_RECOVERY"`.
   - Attach paper receipt numbers to audit logs for Finance reconciliation.

---

## 3. Mandatory Pilot Test Scenarios (13 End-to-End Cases)

Execute every scenario below in staging/pilot before commercial launch and record Pass/Fail in the sign-off log.

### Scenario 1: Normal Customer Booking
- **Precondition**: Location active, slot `A-01` `VACANT`, customer registered.
- **Steps**: Customer searches location -> selects entry/exit time -> selects `A-01` -> enters vehicle plate -> initiates checkout -> completes SSLCommerz payment.
- **Expected Result**: Temporary hold (`HELD`) transitions atomically to `RESERVED`; payment verified server-side (`SUCCEEDED`); cryptographically signed QR ticket (`ACTIVE`) displayed & emailed; slot shows Yellow (`RESERVED`) on live map.

### Scenario 2: Walk-In Customer
- **Precondition**: Unbooked driver arrives at entry lane; `VACANT` slot available.
- **Steps**: Gate Operator / Location Manager creates walk-in reservation (`WALK_IN`) for available slot -> collects cash or initiates payment -> generates/prints QR ticket or grants entry.
- **Expected Result**: Slot is immediately locked against online double-booking; entry event (`ENTRY_GRANTED`) recorded with operator ID and timestamp.

### Scenario 3: Customer Arriving Late
- **Precondition**: Confirmed reservation starting at `10:00`, `no_show_minutes = 60`, `grace_period_minutes = 15`.
- **Sub-case A (Within no-show window, e.g. `10:30`)**: Operator scans QR at entry -> system validates `ACTIVE` ticket -> `ENTRY_GRANTED`, slot becomes `OCCUPIED` (Red).
- **Sub-case B (Beyond no-show window, e.g. `11:15`)**: No-show job/check marks reservation `NO_SHOW` and releases slot (`VACANT`, Green); scan is rejected (`ENTRY_DENIED`) with clear expiration/no-show message.

### Scenario 4: Customer Overstaying
- **Precondition**: Reservation booked `10:00–12:00`, `grace_period_minutes = 15`. Vehicle exits at `13:30`.
- **Steps**: Gate Operator scans QR at exit (`POST /api/v1/gates/scan-exit`).
- **Expected Result**: Backend calculates overtime beyond `12:15` using the location's pricing policy and returns `additional_charge_due > 0`. Exit is held until overstay payment is confirmed (`CASH` or SSLCommerz); once paid, exit is authorized (`EXIT_GRANTED`), reservation becomes `COMPLETED`, and slot is released to `VACANT`.

### Scenario 5: Customer Cancellation
- **Precondition**: Customer has `RESERVED` booking prior to entry.
- **Steps**: Customer opens **My Bookings** -> clicks **Cancel Reservation** (`POST /api/v1/reservations/{id}/cancel`).
- **Expected Result**: Reservation transitions to `CANCELLED`, QR ticket is `REVOKED`, slot immediately returns to `VACANT` for other customers, refund eligibility is calculated per organization policy, and cancellation notification is sent.

### Scenario 6: Duplicate QR Scan
- **Precondition**: Customer already entered using QR ticket (`status = USED_ENTRY`).
- **Steps**: Someone attempts to scan the exact same QR ticket again at entry (replay attack / tailgating).
- **Expected Result**: Backend atomic state check rejects the scan with `ENTRY_DENIED` ("Ticket already used for entry"), logs an invalid scan event on the Gate Dashboard, and triggers no barrier command.

### Scenario 7: Invalid / Tampered QR Ticket
- **Precondition**: Random string, tampered HMAC signature, expired ticket, or ticket for a different location.
- **Steps**: Scan invalid QR at Gate Operator interface.
- **Expected Result**: Backend HMAC/database verification rejects with `ENTRY_DENIED`, logs operator ID, timestamp, and reason in `GateAccessLog`, and displays red alert on Gate Dashboard.

### Scenario 8: Internet Failure
- **Precondition**: Primary ISP unplugged at gate booth.
- **Steps**: Observe 4G/LTE failover; if both disconnected, execute **Section 2 (Offline Operation Procedures)** and reconnect after 15 minutes.
- **Expected Result**: WebSocket gracefully falls back to polling during intermittent drops; full offline entries are cleanly reconciled into PARKFLOW after reconnection without duplicate charges.

### Scenario 9: Scanner Failure
- **Precondition**: Dedicated USB/hardware QR scanner disconnected or unresponsive.
- **Steps**: Gate Operator switches to webcam/device camera scanner in the Gate UI, or manually enters the ticket/reservation code from the customer's screen.
- **Expected Result**: Ticket still undergoes full backend verification; entry/exit proceeds without unverified manual bypass.

### Scenario 10: Barrier Gate Failure
- **Precondition**: Physical barrier fails to acknowledge `OPEN_BARRIER` command (command status becomes `FAILED` or `TIMED_OUT`).
- **Steps**: System alerts Gate Operator; operator opens barrier via physical manual key/button and records **Manual Open** (`POST /api/v1/gates/manual-open`) with reason `"BARRIER_HARDWARE_TIMEOUT"`.
- **Expected Result**: `HardwareCommand` records `TIMED_OUT`/`FAILED` separately from reservation state; `AuditLog` and `GateAccessLog` record `MANUAL_OPEN` with operator identity.

### Scenario 11: Parking Sensor Failure
- **Precondition**: Ultrasonic/magnetic sensor stops sending heartbeats or reports `OCCUPIED` on an empty bay.
- **Steps**: Wait for offline threshold -> observe device offline alert (`OFFLINE`); Security Staff inspects bay and reconciles slot occupancy status in PARKFLOW.
- **Expected Result**: Sensor signal is treated as a device event and reconciled safely without corrupting active reservations.

### Scenario 12: Payment Gateway Timeout
- **Precondition**: Customer starts checkout (`HELD` / `PAYMENT_PENDING`), then abandons SSLCommerz page or gateway times out past `hold_ttl_minutes`.
- **Steps**: Wait for `hold_ttl_minutes` to elapse -> another customer searches for the same slot.
- **Expected Result**: Expired hold is released automatically; slot returns to `VACANT`; late/duplicate checkout callbacks are handled idempotently without double-booking.

### Scenario 13: Refund Request
- **Precondition**: Eligible `SUCCEEDED` payment exists for a cancelled or disputed booking.
- **Steps**: Customer/Manager initiates refund request -> Finance Manager reviews and approves (`POST /api/v1/payments/refunds/{id}/approve`) -> processed with gateway reference.
- **Expected Result**: Refund transitions `REQUESTED` -> `APPROVED` -> `COMPLETED`; payment status updates to `REFUNDED` (or `PARTIALLY_REFUNDED`); duplicate refund attempt on the same payment is blocked.
