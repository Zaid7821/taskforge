import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.errors import AppError
from app.core.security import decode_token
from app.models import User
from app.realtime.hub import hub
from app.services.access import Access, Actor

router = APIRouter(tags=["realtime"])


def _can_read_project(user_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    with get_sessionmaker()() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return False
        try:
            Access(db, Actor(user=user)).require_project(project_id)
            return True
        except AppError:
            return False


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, ticket: str = ""):
    origin = websocket.headers.get("origin")
    if origin and origin not in get_settings().cors_origins:
        await websocket.close(code=4403)
        return
    try:
        user_id = uuid.UUID(decode_token(ticket, "ws")["sub"])
    except (AppError, ValueError, KeyError):
        await websocket.close(code=4401)
        return
    await websocket.accept()
    hub.attach_loop()
    hub.subscribe(f"user:{user_id}", websocket)
    try:
        while True:
            msg = await websocket.receive_json()
            action = msg.get("action")
            if action == "ping":
                await websocket.send_json({"type": "pong"})
                continue
            try:
                project_id = uuid.UUID(str(msg.get("project_id")))
            except ValueError:
                await websocket.send_json({"type": "error", "message": "invalid project_id"})
                continue
            channel = f"project:{project_id}"
            if action == "subscribe":
                if await run_in_threadpool(_can_read_project, user_id, project_id):
                    hub.subscribe(channel, websocket)
                    await websocket.send_json({"type": "subscribed", "project_id": str(project_id)})
                else:
                    await websocket.send_json({"type": "error", "message": "forbidden", "project_id": str(project_id)})
            elif action == "unsubscribe":
                hub.unsubscribe(channel, websocket)
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        hub.drop(websocket)
