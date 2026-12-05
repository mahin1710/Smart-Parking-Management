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
        self._lock = asyncio.Lock()

    async def connect(self, organization_id: uuid.UUID | str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._rooms[str(organization_id)].add(websocket)

    async def disconnect(self, organization_id: uuid.UUID | str, websocket: WebSocket) -> None:
        async with self._lock:
            room = self._rooms.get(str(organization_id))
            if room and websocket in room:
                room.remove(websocket)

    async def broadcast_to_org(self, organization_id: uuid.UUID | str, event_type: str, payload: dict[str, Any]) -> None:
        message = json.dumps({"event": event_type, "data": payload}, default=str)
        room = list(self._rooms.get(str(organization_id), set()))
        dead: list[WebSocket] = []
        for ws in room:
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._rooms[str(organization_id)].discard(ws)


ws_manager = WebSocketManager()


async def publish_realtime_event(organization_id: uuid.UUID | str, event_type: str, payload: dict[str, Any]) -> None:
    await ws_manager.broadcast_to_org(organization_id, event_type, payload)
    # Also publish to Redis Pub/Sub when Redis is available for multi-worker distribution
    try:
        import redis.asyncio as aioredis
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.publish(
            f"parkflow:events:{organization_id}",
            json.dumps({"event": event_type, "data": payload}, default=str),
        )
        await r.aclose()
    except Exception:
        # Local single-worker fallback already delivered via ws_manager
        pass
