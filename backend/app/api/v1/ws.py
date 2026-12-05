import uuid
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from app.core.security import decode_access_token
from app.core.websocket import ws_manager

router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/{organization_id}")
async def organization_websocket(
    websocket: WebSocket,
    organization_id: uuid.UUID,
    token: str = Query(...),
):
    try:
        payload = decode_access_token(token)
        token_org = payload.get("org_id")
        is_super = payload.get("is_super_admin", False)
        if not is_super and str(organization_id) != str(token_org):
            await websocket.close(code=1008)
            return
    except Exception:
        await websocket.close(code=1008)
        return

    await ws_manager.connect(organization_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(organization_id, websocket)
