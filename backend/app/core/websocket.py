import asyncio
import json
import uuid
from collections import defaultdict
from typing import Any
from fastapi import WebSocket
from app.core.config import get_settings
from app.core.logging import get_logger

settings = get_settings()
logger = get_logger("parkflow.ws")


class WebSocketManager:
    def __init__(self) -> None:
        self._rooms: dict[str, set[WebSocket]] = defaultdict(set)
        self._socket_roles: dict[WebSocket, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        organization_id: uuid.UUID | str,
        websocket: WebSocket,
        *,
        user_id: str | None = None,
        role: str | None = None,
    ) -> None:
        await websocket.accept()
        async with self._lock:
            self._rooms[str(organization_id)].add(websocket)
            self._socket_roles[websocket] = {"user_id": user_id, "role": role}

    async def disconnect(self, organization_id: uuid.UUID | str, websocket: WebSocket) -> None:
        async with self._lock:
            room = self._rooms.get(str(organization_id))
            if room and websocket in room:
                room.remove(websocket)
            self._socket_roles.pop(websocket, None)

    async def broadcast_to_org(self, organization_id: uuid.UUID | str, event_type: str, payload: dict[str, Any]) -> None:
        # Strip any sensitive customer fields before broadcasting to org rooms
        safe_payload = {
            k: v
            for k, v in payload.items()
            if k not in {"customer_email", "customer_phone", "password_hash", "qr_payload"}
        }
        message = json.dumps({"event": event_type, "data": safe_payload}, default=str)
        room = list(self._rooms.get(str(organization_id), set()))
        dead: list[WebSocket] = []
        for ws in room:
            meta = self._socket_roles.get(ws, {})
            # Do not broadcast operational/other-customer events to CUSTOMER sockets unless targeted
            if meta.get("role") == "CUSTOMER" and safe_payload.get("customer_id") and str(safe_payload.get("customer_id")) != str(meta.get("user_id")):
                continue
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._rooms[str(organization_id)].discard(ws)
                    self._socket_roles.pop(ws, None)


ws_manager = WebSocketManager()


async def publish_realtime_event(organization_id: uuid.UUID | str, event_type: str, payload: dict[str, Any]) -> None:
    published_via_redis = False
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=0.5)
        try:
            await r.publish(
                f"parkflow:events:{organization_id}",
                json.dumps({"event": event_type, "data": payload}, default=str),
            )
            published_via_redis = True
        finally:
            await r.aclose()
    except Exception:
        published_via_redis = False

    # Always deliver locally if Redis subscriber is not active (e.g. offline/test mode)
    if not published_via_redis:
        await ws_manager.broadcast_to_org(organization_id, event_type, payload)


async def redis_pubsub_listener() -> None:
    """Subscribe to parkflow:events:* across backend instances and fan out to local WebSockets."""
    try:
        import redis.asyncio as aioredis

        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=1.0)
        pubsub = r.pubsub()
        await pubsub.psubscribe("parkflow:events:*")
        logger.info("Redis Pub/Sub listener subscribed to parkflow:events:*")
        try:
            async for msg in pubsub.listen():
                if msg.get("type") != "pmessage":
                    continue
                channel = str(msg.get("channel", ""))
                org_id = channel.split("parkflow:events:")[-1]
                data = json.loads(msg["data"])
                await ws_manager.broadcast_to_org(org_id, data.get("event", "EVENT"), data.get("data", {}))
        finally:
            await pubsub.unsubscribe("parkflow:events:*")
            await r.aclose()
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.info(f"Redis Pub/Sub listener inactive (using local broadcast fallback): {exc}")
