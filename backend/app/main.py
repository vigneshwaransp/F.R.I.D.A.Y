"""FastAPI application entrypoint, lifecycle wiring, and Windows telemetry broadcaster."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.agents.orchestrator import orchestrator
from app.ai.fish_audio import fish_audio_client
from app.ai.nvidia_client import nvidia_client
from app.api.routes import router, ws_manager
from app.automation import app_launcher
from app.automation.browser_control import browser_controller
from app.automation.windows_control import get_active_window
from app.config import BUNDLE_DIR, PROJECT_ROOT, logger, settings
from app.database.database import init_db
from app.monitoring.system_monitor import get_system_snapshot
from app.security.permissions import permission_manager
from app.voice.audio_player import audio_player
from app.voice.wake_word import voice_manager


async def _telemetry_loop() -> None:
    """Push live system metrics & active window state to UI clients every 2.5 seconds."""
    while True:
        try:
            snap = await asyncio.to_thread(get_system_snapshot, False)
            snap["active_window"] = await asyncio.to_thread(get_active_window)
            await ws_manager.broadcast({"type": "system_telemetry", "data": snap})
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.debug("Telemetry loop error: %s", exc)
        await asyncio.sleep(2.5)


async def _handle_voice_command(text: str, source: str) -> None:
    await ws_manager.broadcast({"type": "user_voice_transcript", "text": text, "source": source})
    await orchestrator.handle_command(user_input=text, source=source, speak_response=True)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    init_db()
    permission_manager.set_broadcaster(ws_manager.broadcast)
    audio_player.set_broadcaster(ws_manager.broadcast)
    orchestrator.set_broadcaster(ws_manager.broadcast)
    voice_manager.set_broadcaster(ws_manager.broadcast)
    voice_manager.set_command_handler(_handle_voice_command)

    audio_player.warmup()
    loop = asyncio.get_running_loop()
    await voice_manager.start(loop)
    app_warm_task = asyncio.create_task(asyncio.to_thread(app_launcher.get_discovered_apps, True))
    telemetry_task = asyncio.create_task(_telemetry_loop())

    logger.info("F.R.I.D.A.Y. Backend online at http://%s:%s", settings.FRIDAY_HOST, settings.FRIDAY_PORT)
    try:
        yield
    finally:
        app_warm_task.cancel()
        telemetry_task.cancel()
        await voice_manager.stop()
        await browser_controller.close()
        await nvidia_client.close()
        await fish_audio_client.close()
        logger.info("F.R.I.D.A.Y. Backend shutdown complete.")


app = FastAPI(
    title="F.R.I.D.A.Y. AI Desktop Assistant",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

# Serve built React frontend in production / packaged Windows executable mode
frontend_candidates = [
    BUNDLE_DIR / "frontend" / "dist",
    PROJECT_ROOT / "frontend" / "dist",
]
for frontend_dist in frontend_candidates:
    if frontend_dist.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
        break


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.FRIDAY_HOST,
        port=settings.FRIDAY_PORT,
        reload=False,
    )
