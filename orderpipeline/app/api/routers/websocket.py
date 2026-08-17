from __future__ import annotations

import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from orderpipeline.app.config import get_settings
from orderpipeline.app.infrastructure.dashboard import build_snapshot

logger = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    broadcaster = ws.app.state.pipeline.broadcaster
    await broadcaster.connect(ws)
    try:
        snapshot = await build_snapshot(
            ws.app.state.pipeline, ws.app.state.http_client, get_settings().downstream_simulator_url
        )
        await ws.send_text(json.dumps({"type": "snapshot", **snapshot}, default=str))
        while True:
            # read-only for the client, but we must still read to detect a disconnect
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("websocket connection failed")
    finally:
        await broadcaster.disconnect(ws)
