"""
PARKFLOW Hardware & IoT Device Simulator
Simulates QR scanners, barrier gates, ultrasonic/magnetic parking sensors, and MQTT/HTTP flows.

Usage:
  python simulator.py heartbeat
  python simulator.py arrival --slot-id <UUID>
  python simulator.py scan --direction ENTRY --qr PFQR.xxx.yyy
  python simulator.py ack --command-id <UUID> --success true
  python simulator.py departure --slot-id <UUID>
  python simulator.py disconnect
  python simulator.py full-flow --slot-id <UUID> --qr PFQR.xxx.yyy
"""

import argparse
from datetime import datetime, timezone
import json
import sys
import uuid
import httpx


def _build_headers(device_code: str, device_token: str) -> dict[str, str]:
    return {
        "X-Device-Code": device_code,
        "X-Device-Token": device_token,
        "X-Device-Nonce": str(uuid.uuid4()),
        "X-Device-Timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _print_resp(label: str, resp: httpx.Response) -> dict:
    print(f"[{label}] HTTP {resp.status_code}")
    data = resp.json()
    print(json.dumps(data, indent=2))
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="PARKFLOW Hardware Simulator")
    parser.add_argument("--base-url", default="http://localhost:8000/api/v1")
    parser.add_argument("--device-code", default="DEV-GUL-QR-01")
    parser.add_argument("--device-token", default="dev-secret-gul-qr-01")

    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("heartbeat", help="Send device heartbeat")
    sub.add_parser("disconnect", help="Simulate device disconnection")

    arr_p = sub.add_parser("arrival", help="Simulate vehicle arrival (sensor occupied)")
    arr_p.add_argument("--slot-id", required=True)
    arr_p.add_argument("--sensor-type", default="ULTRASONIC")

    dep_p = sub.add_parser("departure", help="Simulate vehicle departure (sensor available)")
    dep_p.add_argument("--slot-id", required=True)
    dep_p.add_argument("--sensor-type", default="ULTRASONIC")

    scan_p = sub.add_parser("scan", help="Simulate QR gate scan & barrier ack")
    scan_p.add_argument("--direction", choices=["ENTRY", "EXIT"], required=True)
    scan_p.add_argument("--qr", required=True)
    scan_p.add_argument("--plate", default=None)
    scan_p.add_argument("--auto-ack", action="store_true", help="Automatically acknowledge OPEN_BARRIER command")

    ack_p = sub.add_parser("ack", help="Acknowledge or fail a hardware gate command")
    ack_p.add_argument("--command-id", required=True)
    ack_p.add_argument("--success", choices=["true", "false"], default="true")
    ack_p.add_argument("--error", default=None)

    sensor_p = sub.add_parser("sensor", help="Simulate ultrasonic/magnetic slot occupancy sensor")
    sensor_p.add_argument("--slot-id", required=True)
    sensor_p.add_argument("--occupied", choices=["true", "false"], required=True)
    sensor_p.add_argument("--sensor-type", default="ULTRASONIC")

    full_p = sub.add_parser("full-flow", help="Simulate arrival -> QR entry -> gate ack -> QR exit -> departure")
    full_p.add_argument("--slot-id", required=True)
    full_p.add_argument("--qr", required=True)

    args = parser.parse_args()

    with httpx.Client(timeout=10.0) as client:
        if args.command == "heartbeat":
            resp = client.post(
                f"{args.base_url}/hardware/heartbeat",
                headers=_build_headers(args.device_code, args.device_token),
                json={"firmware_version": "v2.5.0-sim", "telemetry": {"cpu_temp": 41.2, "signal_dbm": -58}},
            )
            _print_resp("HEARTBEAT", resp)

        elif args.command == "disconnect":
            resp = client.post(
                f"{args.base_url}/hardware/disconnect",
                headers=_build_headers(args.device_code, args.device_token),
            )
            _print_resp("DISCONNECT", resp)

        elif args.command in ("arrival", "departure", "sensor"):
            occupied = True if args.command == "arrival" else False if args.command == "departure" else (args.occupied == "true")
            resp = client.post(
                f"{args.base_url}/hardware/sensor-event",
                headers=_build_headers(args.device_code, args.device_token),
                json={"slot_id": args.slot_id, "occupied": occupied, "sensor_type": args.sensor_type},
            )
            _print_resp("SENSOR_EVENT", resp)

        elif args.command == "scan":
            resp = client.post(
                f"{args.base_url}/hardware/gate-scan",
                headers=_build_headers(args.device_code, args.device_token),
                json={"direction": args.direction, "qr_payload": args.qr, "license_plate": args.plate},
            )
            data = _print_resp("GATE_SCAN", resp)
            if args.auto_ack and data.get("command_id"):
                ack_resp = client.post(
                    f"{args.base_url}/hardware/commands/{data['command_id']}/ack",
                    headers=_build_headers(args.device_code, args.device_token),
                    json={"success": True},
                )
                _print_resp("GATE_OPEN_ACK", ack_resp)

        elif args.command == "ack":
            resp = client.post(
                f"{args.base_url}/hardware/commands/{args.command_id}/ack",
                headers=_build_headers(args.device_code, args.device_token),
                json={"success": args.success == "true", "error_message": args.error},
            )
            _print_resp("COMMAND_ACK", resp)

        elif args.command == "full-flow":
            _print_resp(
                "1_HEARTBEAT",
                client.post(
                    f"{args.base_url}/hardware/heartbeat",
                    headers=_build_headers(args.device_code, args.device_token),
                    json={"firmware_version": "v2.5.0-sim", "telemetry": {"mode": "full-flow"}},
                ),
            )
            scan_in = _print_resp(
                "2_QR_ENTRY",
                client.post(
                    f"{args.base_url}/hardware/gate-scan",
                    headers=_build_headers(args.device_code, args.device_token),
                    json={"direction": "ENTRY", "qr_payload": args.qr},
                ),
            )
            if scan_in.get("command_id"):
                _print_resp(
                    "3_BARRIER_OPEN_ACK",
                    client.post(
                        f"{args.base_url}/hardware/commands/{scan_in['command_id']}/ack",
                        headers=_build_headers(args.device_code, args.device_token),
                        json={"success": True},
                    ),
                )
            _print_resp(
                "4_SENSOR_OCCUPIED",
                client.post(
                    f"{args.base_url}/hardware/sensor-event",
                    headers=_build_headers(args.device_code, args.device_token),
                    json={"slot_id": args.slot_id, "occupied": True, "sensor_type": "ULTRASONIC"},
                ),
            )
            scan_out = _print_resp(
                "5_QR_EXIT",
                client.post(
                    f"{args.base_url}/hardware/gate-scan",
                    headers=_build_headers(args.device_code, args.device_token),
                    json={"direction": "EXIT", "qr_payload": args.qr},
                ),
            )
            if scan_out.get("command_id"):
                _print_resp(
                    "6_EXIT_BARRIER_ACK",
                    client.post(
                        f"{args.base_url}/hardware/commands/{scan_out['command_id']}/ack",
                        headers=_build_headers(args.device_code, args.device_token),
                        json={"success": True},
                    ),
                )
            _print_resp(
                "7_SENSOR_VACANT",
                client.post(
                    f"{args.base_url}/hardware/sensor-event",
                    headers=_build_headers(args.device_code, args.device_token),
                    json={"slot_id": args.slot_id, "occupied": False, "sensor_type": "ULTRASONIC"},
                ),
            )
        else:
            sys.exit(1)


if __name__ == "__main__":
    main()
