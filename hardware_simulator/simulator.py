"""
PARKFLOW Hardware & IoT Device Simulator
Simulates QR scanners, barrier gates, and ultrasonic parking sensors against the live PARKFLOW API.

Usage:
  python simulator.py --base-url http://localhost:8000/api/v1 --device-code DEV-GUL-QR-01 --device-token dev-secret-gul-qr-01 heartbeat
  python simulator.py --device-code DEV-GUL-QR-01 --device-token dev-secret-gul-qr-01 scan --direction ENTRY --qr PFQR.xxx.yyy
  python simulator.py --device-code DEV-GUL-QR-01 --device-token dev-secret-gul-qr-01 sensor --slot-id <UUID> --occupied true
"""

import argparse
import json
import sys
import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="PARKFLOW Hardware Simulator")
    parser.add_argument("--base-url", default="http://localhost:8000/api/v1")
    parser.add_argument("--device-code", default="DEV-GUL-QR-01")
    parser.add_argument("--device-token", default="dev-secret-gul-qr-01")

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("heartbeat", help="Send device heartbeat")

    scan_p = sub.add_parser("scan", help="Simulate QR gate scan")
    scan_p.add_argument("--direction", choices=["ENTRY", "EXIT"], required=True)
    scan_p.add_argument("--qr", required=True)
    scan_p.add_argument("--plate", default=None)

    sensor_p = sub.add_parser("sensor", help="Simulate ultrasonic slot occupancy sensor")
    sensor_p.add_argument("--slot-id", required=True)
    sensor_p.add_argument("--occupied", choices=["true", "false"], required=True)

    args = parser.parse_args()
    headers = {
        "X-Device-Code": args.device_code,
        "X-Device-Token": args.device_token,
    }

    with httpx.Client(timeout=10.0) as client:
        if args.command == "heartbeat":
            resp = client.post(
                f"{args.base_url}/hardware/heartbeat",
                headers=headers,
                json={"firmware_version": "v2.4.1-sim", "telemetry": {"cpu_temp": 42.5, "uptime_s": 86400}},
            )
        elif args.command == "scan":
            resp = client.post(
                f"{args.base_url}/hardware/gate-scan",
                headers=headers,
                json={"direction": args.direction, "qr_payload": args.qr, "license_plate": args.plate},
            )
        elif args.command == "sensor":
            resp = client.post(
                f"{args.base_url}/hardware/sensor-event",
                headers=headers,
                json={"slot_id": args.slot_id, "occupied": args.occupied == "true"},
            )
        else:
            sys.exit(1)

        print(f"HTTP {resp.status_code}")
        print(json.dumps(resp.json(), indent=2))


if __name__ == "__main__":
    main()
