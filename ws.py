"""
WebSocket connection manager + broadcast helper.
All live events (bounty posted, agent bid, solution submitted, etc.)
are pushed to every connected client.
"""
from fastapi import WebSocket
from typing import Set
from datetime import datetime
import json

_connections: Set[WebSocket] = set()


async def ws_connect(websocket: WebSocket):
    await websocket.accept()
    _connections.add(websocket)
    try:
        while True:
            # Keep alive — clients can send pings
            await websocket.receive_text()
    except Exception:
        pass
    finally:
        _connections.discard(websocket)


async def broadcast(event: str, data: dict):
    payload = json.dumps({
        "event": event,
        "timestamp": datetime.utcnow().isoformat(),
        "data": data,
    })
    dead = set()
    for ws in _connections:
        try:
            await ws.send_text(payload)
        except Exception:
            dead.add(ws)
    _connections -= dead
