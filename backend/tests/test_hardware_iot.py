import uuid
from datetime import datetime, timedelta, timezone
import pytest

from app.services.hardware_adapter import HTTPDeviceAdapter, MQTTDeviceAdapter


async def login(client, email: str, password: str = "ParkFlow@2026!"):
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.asyncio
async def test_hardware_iot_commands_replay_protection_reconciliation_and_disconnect(client):
    admin = await login(client, "admin@dhakametro.bd")
    gate = await login(client, "gate@dhakametro.bd")
    admin_hdrs = {"Authorization": f"Bearer {admin['access_token']}"}
    gate_hdrs = {"Authorization": f"Bearer {gate['access_token']}"}

    locs = (await client.get("/api/v1/parking/locations", headers=admin_hdrs)).json()
    loc_id = locs[0]["id"]
    slots = (await client.get(f"/api/v1/parking/locations/{loc_id}/slots", headers=admin_hdrs)).json()
    slot_id = slots[0]["id"]

    # 1. Register Ultrasonic Sensor & MQTT Bridge
    reg = await client.post(
        "/api/v1/hardware/devices",
        headers=admin_hdrs,
        json={
            "location_id": loc_id,
            "name": "Ultrasonic Sensor S1",
            "device_code": f"DEV-US-{uuid.uuid4().hex[:6].upper()}",
            "device_type": "ULTRASONIC_SENSOR",
            "config_json": {"threshold_cm": 120, "heartbeat_sec": 30},
        },
    )
    assert reg.status_code == 201, reg.text
    dev_id = reg.json()["device"]["id"]
    dev_code = reg.json()["device"]["device_code"]
    dev_secret = reg.json()["device_secret"]

    # Update device config
    upd = await client.patch(
        f"/api/v1/hardware/devices/{dev_id}",
        headers=admin_hdrs,
        json={"config_json": {"threshold_cm": 100, "heartbeat_sec": 15}},
    )
    assert upd.status_code == 200
    assert upd.json()["metadata_json"]["config"]["threshold_cm"] == 100

    # 2. Stale timestamp rejected (401)
    stale_ts = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    stale = await client.post(
        "/api/v1/hardware/heartbeat",
        headers={
            "X-Device-Code": dev_code,
            "X-Device-Token": dev_secret,
            "X-Device-Timestamp": stale_ts,
        },
        json={"telemetry": {}},
    )
    assert stale.status_code == 401

    # 3. Replay protection via X-Device-Nonce
    nonce = f"nonce-{uuid.uuid4()}"
    dev_hdrs = {
        "X-Device-Code": dev_code,
        "X-Device-Token": dev_secret,
        "X-Device-Nonce": nonce,
        "X-Device-Timestamp": datetime.now(timezone.utc).isoformat(),
    }
    hb1 = await client.post("/api/v1/hardware/heartbeat", headers=dev_hdrs, json={"telemetry": {"temp": 38}})
    assert hb1.status_code == 200
    assert hb1.json()["status"] == "ONLINE"

    hb_replay = await client.post("/api/v1/hardware/heartbeat", headers=dev_hdrs, json={"telemetry": {"temp": 38}})
    assert hb_replay.status_code == 409

    # 4. Sensor reconciliation mismatch detection
    sensor_resp = await client.post(
        "/api/v1/hardware/sensor-event",
        headers={
            "X-Device-Code": dev_code,
            "X-Device-Token": dev_secret,
            "X-Device-Nonce": f"nonce-{uuid.uuid4()}",
        },
        json={"slot_id": slot_id, "occupied": True, "sensor_type": "ULTRASONIC"},
    )
    assert sensor_resp.status_code == 200
    assert sensor_resp.json()["occupancy_status"] == "OCCUPIED"
    assert sensor_resp.json()["reconciled"] == "MISMATCH_UNBOOKED_OCCUPANCY"

    # Reset slot vacant
    await client.post(
        "/api/v1/hardware/sensor-event",
        headers={"X-Device-Code": dev_code, "X-Device-Token": dev_secret},
        json={"slot_id": slot_id, "occupied": False, "sensor_type": "ULTRASONIC"},
    )

    # 5. Hardware command dispatch & ack (PENDING -> ACKNOWLEDGED)
    cmd = await client.post(
        "/api/v1/hardware/commands",
        headers=gate_hdrs,
        json={"device_id": dev_id, "command_type": "OPEN_BARRIER", "payload_json": {"lane": "ENTRY-1"}},
    )
    assert cmd.status_code == 201
    cmd_id = cmd.json()["id"]
    assert cmd.json()["status"] == "PENDING"

    ack = await client.post(
        f"/api/v1/hardware/commands/{cmd_id}/ack",
        headers={"X-Device-Code": dev_code, "X-Device-Token": dev_secret},
        json={"success": True},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    # 6. Disconnect simulation -> OFFLINE + event history
    disc = await client.post(
        "/api/v1/hardware/disconnect",
        headers={"X-Device-Code": dev_code, "X-Device-Token": dev_secret},
    )
    assert disc.status_code == 200
    assert disc.json()["status"] == "OFFLINE"

    events = await client.get(f"/api/v1/hardware/devices/{dev_id}/events", headers=admin_hdrs)
    assert events.status_code == 200
    event_types = {e["event_type"] for e in events.json()}
    assert {"HEARTBEAT", "SENSOR_OCCUPIED", "COMMAND_ACK", "DISCONNECTED"}.issubset(event_types)

    # 7. Verify HTTP & MQTT adapter signing
    http_sig = HTTPDeviceAdapter().sign_payload(dev_secret, {"ok": True}, "123", "n1")
    mqtt_adapter = MQTTDeviceAdapter()
    mqtt_sig = mqtt_adapter.sign_payload(dev_secret, {"ok": True}, "123", "n1")
    assert http_sig == mqtt_sig
    assert mqtt_adapter.command_topic("org1", "loc1", dev_code) == f"parkflow/org1/loc1/{dev_code}/commands"

