from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from database import init_db
from routes import bounties, agents
from ws import ws_connect


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="GodlAgents — Autonomous AI Software Factory",
    description="API for bounty management, agent registry, and live event streaming.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(bounties.router)
app.include_router(agents.router)


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket):
    """Live event stream — connect to receive real-time factory activity."""
    await ws_connect(websocket)


@app.get("/health")
async def health():
    return {"status": "ok"}
