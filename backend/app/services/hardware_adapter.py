from abc import ABC, abstractmethod
import hashlib
import hmac
import json
from typing import Any
from app.core.logging import get_logger

logger = get_logger("parkflow.hardware.adapter")


class DeviceAdapterInterface(ABC):
    """Abstract adapter decoupling PARKFLOW core from physical/network device protocols."""

    @abstractmethod
    async def send_command(
        self,
        *,
        device_code: str,
        organization_id: str,
        location_id: str,
        command_id: str,
        command_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    def sign_payload(self, secret: str, body: dict[str, Any], timestamp: str, nonce: str) -> str:
        ...


class HTTPDeviceAdapter(DeviceAdapterInterface):
    """HTTP webhook / polling adapter with HMAC-SHA256 request signing."""

    async def send_command(
        self,
        *,
        device_code: str,
        organization_id: str,
        location_id: str,
        command_id: str,
        command_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        logger.info(f"HTTP command queued for {device_code}: {command_type} ({command_id})")
        return {"transport": "HTTP", "queued": True, "command_id": command_id}

    def sign_payload(self, secret: str, body: dict[str, Any], timestamp: str, nonce: str) -> str:
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
        msg = f"{timestamp}.{nonce}.{canonical}".encode("utf-8")
        return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


class MQTTDeviceAdapter(DeviceAdapterInterface):
    """MQTT broker adapter publishing commands to parkflow/{org}/{loc}/{device}/commands."""

    def __init__(self, broker_host: str = "localhost", broker_port: int = 1883) -> None:
        self.broker_host = broker_host
        self.broker_port = broker_port

    def command_topic(self, organization_id: str, location_id: str, device_code: str) -> str:
        return f"parkflow/{organization_id}/{location_id}/{device_code}/commands"

    def event_topic(self, organization_id: str, location_id: str, device_code: str) -> str:
        return f"parkflow/{organization_id}/{location_id}/{device_code}/events"

    async def send_command(
        self,
        *,
        device_code: str,
        organization_id: str,
        location_id: str,
        command_id: str,
        command_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        topic = self.command_topic(organization_id, location_id, device_code)
        envelope = {
            "command_id": command_id,
            "command_type": command_type,
            "payload": payload,
        }
        # Publish via paho-mqtt if installed & broker reachable; otherwise return queued envelope
        try:
            import paho.mqtt.publish as mqtt_publish  # type: ignore

            mqtt_publish.single(
                topic,
                payload=json.dumps(envelope),
                hostname=self.broker_host,
                port=self.broker_port,
            )
            return {"transport": "MQTT", "published": True, "topic": topic, "command_id": command_id}
        except Exception:
            logger.info(f"MQTT broker unavailable locally; command {command_id} staged for topic {topic}")
            return {"transport": "MQTT", "published": False, "staged": True, "topic": topic, "command_id": command_id}

    def sign_payload(self, secret: str, body: dict[str, Any], timestamp: str, nonce: str) -> str:
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
        msg = f"{timestamp}.{nonce}.{canonical}".encode("utf-8")
        return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def get_device_adapter(device_type: str) -> DeviceAdapterInterface:
    if device_type == "MQTT_BRIDGE":
        return MQTTDeviceAdapter()
    return HTTPDeviceAdapter()

