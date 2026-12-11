"""FastAPI REST & WebSocket API routes for FRIDAY."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.agents.memory_agent import memory_agent
from app.agents.orchestrator import orchestrator
from app.ai.fish_audio import fish_audio_client
from app.ai.groq_client import groq_client
from app.ai.nvidia_client import nvidia_client
from app.automation.app_launcher import find_installed_apps
from app.automation.windows_control import get_active_window, list_open_windows
from app.config import mask_secret, settings, update_env_setting
from app.monitoring.system_monitor import get_system_snapshot
from app.security.permissions import emergency_stop, permission_manager
from app.voice.audio_player import audio_player
from app.voice.wake_word import voice_manager

router = APIRouter()


class ConnectionManager:
    """Broadcasts live telemetry, agent progress, tokens, and approvals to connected UIs."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        if not self._connections:
            return
        dead: list[WebSocket] = []
        raw = json.dumps(payload, default=str)
        for ws in list(self._connections):
            try:
                await ws.send_text(raw)
            except Exception:
                dead.append(ws)
        for d in dead:
            self._connections.discard(d)


ws_manager = ConnectionManager()


class CommandRequest(BaseModel):
    text: str
    session_id: str = "default"
    speak_response: bool = True


class MemoryCreateRequest(BaseModel):
    category: str = "fact"
    key: str
    value: str
    approved: bool = True


class MemoryUpdateRequest(BaseModel):
    key: Optional[str] = None
    value: str


class SettingsUpdateRequest(BaseModel):
    groq_api_key: Optional[str] = None
    groq_model: Optional[str] = None
    groq_vision_model: Optional[str] = None
    fish_audio_api_key: Optional[str] = None
    fish_audio_voice_id: Optional[str] = None
    fish_audio_model: Optional[str] = None
    tts_speed: Optional[float] = None
    tts_volume: Optional[float] = None
    tts_enabled: Optional[bool] = None
    screen_awareness_authorized: Optional[bool] = None
    admin_pin: Optional[str] = None


class ApprovalDecisionRequest(BaseModel):
    approved: bool


class VoiceModeRequest(BaseModel):
    mode: str


class PrivacyMuteRequest(BaseModel):
    muted: bool


class SpeakRequest(BaseModel):
    text: str


@router.get("/api/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "online",
        "app": "F.R.I.D.A.Y.",
        "llm_provider": settings.LLM_PROVIDER,
        "nvidia_configured": nvidia_client.is_configured(),
        "groq_configured": groq_client.is_configured(),
        "fish_audio_configured": fish_audio_client.is_configured(),
        "voice": voice_manager.status(),
        "emergency_stopped": emergency_stop.is_stopped(),
    }


@router.post("/api/command")
async def submit_command(req: CommandRequest) -> Dict[str, Any]:
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Command text cannot be empty.")
    return await orchestrator.handle_command(
        user_input=text,
        source="text",
        session_id=req.session_id,
        speak_response=req.speak_response,
    )


@router.post("/api/emergency-stop")
async def trigger_emergency_stop() -> Dict[str, Any]:
    res = emergency_stop.trigger_stop()
    await audio_player.interrupt()
    await ws_manager.broadcast({"type": "emergency_stop", **res})
    return res


@router.get("/api/conversation")
async def get_conversation(session_id: str = "default", limit: int = 40) -> Dict[str, Any]:
    return {"messages": memory_agent.get_recent_messages(session_id=session_id, limit=limit)}


@router.delete("/api/conversation")
async def clear_conversation(session_id: str = "default") -> Dict[str, Any]:
    deleted = memory_agent.clear_conversation(session_id=session_id)
    return {"deleted": deleted}


@router.get("/api/memories")
async def list_memories(query: str = "", category: Optional[str] = None) -> Dict[str, Any]:
    return {"memories": memory_agent.list_memories(query=query, category=category)}


@router.post("/api/memories")
async def add_memory(req: MemoryCreateRequest) -> Dict[str, Any]:
    res = memory_agent.save_memory(req.category, req.key, req.value, approved=req.approved)
    if not res.get("success"):
        raise HTTPException(status_code=400, detail=res.get("error", "Invalid memory"))
    return res


@router.put("/api/memories/{memory_id}")
async def edit_memory(memory_id: int, req: MemoryUpdateRequest) -> Dict[str, Any]:
    res = memory_agent.update_memory(memory_id, req.value, req.key)
    if not res.get("success"):
        raise HTTPException(status_code=404, detail=res.get("error", "Memory not found"))
    return res


@router.delete("/api/memories/{memory_id}")
async def remove_memory(memory_id: int) -> Dict[str, Any]:
    ok = memory_agent.delete_memory(memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"deleted": True, "id": memory_id}


@router.get("/api/actions")
async def list_recent_actions(limit: int = 25) -> Dict[str, Any]:
    return {"actions": memory_agent.get_recent_actions(limit=limit)}


@router.get("/api/approvals")
async def list_approvals() -> Dict[str, Any]:
    return {"approvals": permission_manager.list_pending()}


@router.post("/api/approvals/{approval_id}")
async def resolve_approval(approval_id: str, req: ApprovalDecisionRequest) -> Dict[str, Any]:
    ok = permission_manager.resolve_approval(approval_id, approved=req.approved)
    if not ok:
        raise HTTPException(status_code=404, detail="Approval request not found")
    await ws_manager.broadcast(
        {"type": "approval_resolved", "id": approval_id, "approved": req.approved}
    )
    return {"resolved": True, "id": approval_id, "approved": req.approved}


@router.get("/api/system/metrics")
async def system_metrics() -> Dict[str, Any]:
    snap = await asyncio.to_thread(get_system_snapshot, True)
    snap["active_window"] = get_active_window()
    snap["open_windows"] = list_open_windows(limit=12)
    return snap


@router.get("/api/apps")
async def installed_apps(query: str = "") -> Dict[str, Any]:
    apps = await asyncio.to_thread(find_installed_apps, query, 40)
    return {"apps": apps}


@router.get("/api/settings")
async def get_settings() -> Dict[str, Any]:
    """Return masked credential status and runtime preferences (never full secrets)."""
    return {
        "llm_provider": settings.LLM_PROVIDER,
        "nvidia_configured": nvidia_client.is_configured(),
        "nvidia_key_preview": mask_secret(settings.NVIDIA_API_KEY),
        "nvidia_model": settings.NVIDIA_MODEL,
        "nvidia_vision_model": settings.NVIDIA_VISION_MODEL,
        "groq_configured": groq_client.is_configured(),
        "groq_key_preview": mask_secret(settings.GROQ_API_KEY),
        "groq_model": settings.GROQ_MODEL,
        "groq_vision_model": settings.GROQ_VISION_MODEL,
        "groq_stt_model": settings.GROQ_STT_MODEL,
        "fish_audio_configured": fish_audio_client.is_configured(),
        "fish_audio_key_preview": mask_secret(settings.FISH_AUDIO_API_KEY),
        "fish_audio_voice_id": settings.FISH_AUDIO_VOICE_ID,
        "fish_audio_model": settings.FISH_AUDIO_MODEL,
        "tts_speed": settings.TTS_SPEED,
        "tts_volume": settings.TTS_VOLUME,
        "tts_enabled": settings.TTS_ENABLED,
        "voice_mode": voice_manager.status()["mode"],
        "screen_awareness_authorized": settings.SCREEN_AWARENESS_AUTHORIZED,
        "admin_pin_enabled": bool((settings.FRIDAY_ADMIN_PIN or "").strip()),
    }


@router.put("/api/settings")
async def update_settings(req: SettingsUpdateRequest) -> Dict[str, Any]:
    if not permission_manager.verify_admin_pin(req.admin_pin):
        raise HTTPException(status_code=403, detail="Invalid local administrator PIN.")

    if req.groq_api_key is not None and req.groq_api_key.strip():
        update_env_setting("GROQ_API_KEY", req.groq_api_key.strip())
    if req.groq_model:
        update_env_setting("GROQ_MODEL", req.groq_model.strip())
    if req.groq_vision_model:
        update_env_setting("GROQ_VISION_MODEL", req.groq_vision_model.strip())
    if req.fish_audio_api_key is not None and req.fish_audio_api_key.strip():
        update_env_setting("FISH_AUDIO_API_KEY", req.fish_audio_api_key.strip())
    if req.fish_audio_voice_id:
        update_env_setting("FISH_AUDIO_VOICE_ID", req.fish_audio_voice_id.strip())
    if req.fish_audio_model:
        update_env_setting("FISH_AUDIO_MODEL", req.fish_audio_model.strip())
    if req.tts_speed is not None:
        settings.TTS_SPEED = max(0.5, min(2.0, float(req.tts_speed)))
    if req.tts_volume is not None:
        audio_player.set_volume(req.tts_volume)
    if req.tts_enabled is not None:
        settings.TTS_ENABLED = bool(req.tts_enabled)
    if req.screen_awareness_authorized is not None:
        settings.SCREEN_AWARENESS_AUTHORIZED = bool(req.screen_awareness_authorized)

    return await get_settings()


@router.post("/api/settings/test-connections")
async def test_api_connections() -> Dict[str, Any]:
    nvidia_res, groq_res, fish_res = await asyncio.gather(
        nvidia_client.test_connection(),
        groq_client.test_connection(),
        fish_audio_client.test_connection(),
    )
    return {"nvidia": nvidia_res, "groq": groq_res, "fish_audio": fish_res}


@router.get("/api/voice/status")
async def voice_status() -> Dict[str, Any]:
    return voice_manager.status()


@router.post("/api/voice/mode")
async def set_voice_mode(req: VoiceModeRequest) -> Dict[str, Any]:
    try:
        return await voice_manager.set_mode(req.mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/voice/privacy")
async def set_privacy_mute(req: PrivacyMuteRequest) -> Dict[str, Any]:
    return await voice_manager.set_privacy_mute(req.muted)


@router.post("/api/voice/ptt/start")
async def ptt_start() -> Dict[str, Any]:
    return voice_manager.start_push_to_talk()


@router.post("/api/voice/ptt/stop")
async def ptt_stop() -> Dict[str, Any]:
    return await voice_manager.stop_push_to_talk()


@router.post("/api/voice/upload")
async def upload_voice_audio(audio: UploadFile = File(...)) -> Dict[str, Any]:
    data = await audio.read()
    fname = audio.filename or "browser_mic.webm"
    return await voice_manager.process_uploaded_audio(data, filename=fname, source="browser_mic")


@router.post("/api/voice/speak")
async def speak_text(req: SpeakRequest) -> Dict[str, Any]:
    return await audio_player.speak(req.text)


@router.post("/api/voice/interrupt")
async def interrupt_speech() -> Dict[str, Any]:
    await audio_player.interrupt()
    return {"interrupted": True}


@router.get("/api/screenshots/{filename}")
async def get_screenshot(filename: str) -> FileResponse:
    safe_name = filename.replace("/", "").replace("\\", "")
    file_path = settings.screenshots_dir / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Screenshot not found")
    return FileResponse(str(file_path))


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws_manager.connect(ws)
    try:
        await ws.send_text(
            json.dumps(
                {
                    "type": "connected",
                    "voice": voice_manager.status(),
                    "groq_configured": groq_client.is_configured(),
                    "fish_audio_configured": fish_audio_client.is_configured(),
                }
            )
        )
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            mtype = msg.get("type")
            if mtype == "command" and msg.get("text"):
                asyncio.create_task(
                    orchestrator.handle_command(
                        user_input=str(msg["text"]),
                        source=str(msg.get("source", "text")),
                        session_id=str(msg.get("session_id", "default")),
                        speak_response=bool(msg.get("speak_response", True)),
                    )
                )
            elif mtype == "emergency_stop":
                res = emergency_stop.trigger_stop()
                await audio_player.interrupt()
                await ws_manager.broadcast({"type": "emergency_stop", **res})
            elif mtype == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
    except Exception:
        ws_manager.disconnect(ws)
