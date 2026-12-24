from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .auth import seed_admin
from .config import ROOT_DIR, settings
from .database import AsyncSessionLocal, Base, engine
from .routers import auth as auth_router
from .routers import matches as matches_router
from .simulator import simulator
from .ws import hub


async def _on_simulated_ball(ball: dict) -> None:
    await hub.broadcast(ball["matchId"], ball)


@asynccontextmanager
async def lifespan(app: FastAPI):
    simulator.set_on_ball(_on_simulated_ball)
    if engine is not None and AsyncSessionLocal is not None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with AsyncSessionLocal() as db:
            await seed_admin(db)
        simulator.start()
    yield
    await simulator.stop()
    if engine is not None:
        await engine.dispose()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(matches_router.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    matchId: str = Query(default="demo"),
    since: int = Query(default=0, ge=0),
):
    client = await hub.connect(websocket, matchId, since=since)
    try:
        while True:
            # Keep connection open; ignore client text pings/messages for now
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(matchId, client)


# Serve the built React app when frontend/dist exists (single-service deployment)
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        candidate = (FRONTEND_DIST / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(FRONTEND_DIST.resolve())):
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
