import uuid
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.core.websocket import ws_manager
from app.db.session import get_db
from app.models.auth import OrganizationMembership, User

router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/{organization_id}")
async def organization_websocket(
    websocket: WebSocket,
    organization_id: uuid.UUID,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    try:
        payload = decode_access_token(token)
        if payload.get("type") != "access":
            await websocket.close(code=1008)
            return
        user_id = uuid.UUID(payload["sub"])
        user = (await db.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))).scalar_one_or_none()
        if not user:
            await websocket.close(code=1008)
            return

        role = payload.get("role")
        if not user.is_super_admin:
            membership = (
                await db.execute(
                    select(OrganizationMembership).where(
                        OrganizationMembership.user_id == user.id,
                        OrganizationMembership.organization_id == organization_id,
                        OrganizationMembership.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if not membership:
                await websocket.close(code=1008)
                return
            role = membership.role
    except Exception:
        await websocket.close(code=1008)
        return

    await ws_manager.connect(organization_id, websocket, user_id=str(user.id), role=role)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"event":"PONG","data":{}}')
    except WebSocketDisconnect:
        await ws_manager.disconnect(organization_id, websocket)
