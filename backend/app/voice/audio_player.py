"""Non-overlapping, interruptible audio playback manager for FRIDAY's Fish Audio voice."""

from __future__ import annotations

import asyncio
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

from app.ai.fish_audio import fish_audio_client, split_speech_chunks
from app.config import logger, settings
from app.security.permissions import emergency_stop

EventBroadcaster = Callable[[Dict[str, Any]], Awaitable[None]]


class AudioPlayer:
    """Plays Fish Audio speech sequentially with instant interruption and Windows SAPI backup."""

    def __init__(self) -> None:
        self._play_lock = asyncio.Lock()
        self._stop_flag = threading.Event()
        self._mixer_ready = False
        self._is_speaking = False
        self._last_spoke_at: float = 0.0
        self._broadcaster: Optional[EventBroadcaster] = None
        emergency_stop.register_callback(self.stop_sync)

    def set_broadcaster(self, broadcaster: EventBroadcaster) -> None:
        self._broadcaster = broadcaster

    async def _emit(self, payload: Dict[str, Any]) -> None:
        if self._broadcaster:
            try:
                await self._broadcaster(payload)
            except Exception as exc:
                logger.debug("AudioPlayer broadcaster error: %s", exc)

    def warmup(self) -> bool:
        """Pre-initialize pygame.mixer at startup to eliminate first-reply audio delay."""
        return self._ensure_mixer()

    def _ensure_mixer(self) -> bool:
        if self._mixer_ready:
            return True
        try:
            import pygame

            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
            self._mixer_ready = True
            return True
        except Exception as exc:
            logger.warning("pygame.mixer unavailable (%s); using fallback.", exc)
            return False

    @property
    def is_speaking(self) -> bool:
        return self._is_speaking

    @property
    def in_echo_cooldown(self) -> bool:
        """True while speaking or within 0.85s after speaking to prevent mic feedback."""
        return self._is_speaking or (time.monotonic() - self._last_spoke_at < 0.85)

    def stop_sync(self) -> None:
        """Immediately stop any active audio playback (thread-safe)."""
        self._stop_flag.set()
        self._is_speaking = False
        self._last_spoke_at = time.monotonic()
        if self._mixer_ready:
            try:
                import pygame

                if pygame.mixer.get_init():
                    pygame.mixer.music.stop()
                    pygame.mixer.music.unload()
            except Exception:
                pass

    async def interrupt(self) -> None:
        """Interrupt active speech and notify UI."""
        self.stop_sync()
        await self._emit({"type": "voice_state", "state": "idle", "speaking": False})

    def set_volume(self, volume: float) -> float:
        vol = max(0.0, min(1.0, float(volume)))
        settings.TTS_VOLUME = vol
        if self._mixer_ready:
            try:
                import pygame

                if pygame.mixer.get_init():
                    pygame.mixer.music.set_volume(vol)
            except Exception:
                pass
        return vol

    def _play_file_blocking(self, file_path: Path, volume: float) -> None:
        import pygame

        if not self._ensure_mixer():
            return
        pygame.mixer.music.load(str(file_path))
        pygame.mixer.music.set_volume(max(0.0, min(1.0, volume)))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            if self._stop_flag.is_set() or emergency_stop.is_stopped():
                pygame.mixer.music.stop()
                break
            time.sleep(0.04)
        try:
            pygame.mixer.music.unload()
        except Exception:
            pass

    def _windows_sapi_speak_blocking(self, text: str) -> None:
        """Backup offline Windows voice when Fish Audio is unreachable."""
        try:
            safe_txt = text.replace("'", "''")[:500]
            vol = int(max(0, min(100, settings.TTS_VOLUME * 100)))
            ps = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.Volume = {vol}; "
                f"$s.Speak('{safe_txt}')"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                timeout=15,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
            )
        except Exception as exc:
            logger.debug("Windows SAPI fallback failed: %s", exc)

    async def speak(
        self,
        text: str,
        interrupt_current: bool = True,
        speed: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Synthesize text via Fish Audio and play without overlapping."""
        if not text or not text.strip():
            return {"spoken": False, "reason": "empty_text"}

        if not settings.TTS_ENABLED:
            return {"spoken": False, "fallback_text": text, "reason": "tts_disabled"}

        if interrupt_current and self._is_speaking:
            self.stop_sync()

        async with self._play_lock:
            self._stop_flag.clear()
            if emergency_stop.is_stopped():
                return {"spoken": False, "fallback_text": text, "reason": "emergency_stop"}

            chunks = split_speech_chunks(text, max_chars=280, first_chunk_max=110)
            if not chunks:
                return {"spoken": False, "fallback_text": text, "reason": "no_speakable_text"}

            self._is_speaking = True
            await self._emit({"type": "voice_state", "state": "speaking", "speaking": True})

            played_chunks = 0
            last_error = ""
            pending_task: Optional[asyncio.Task[Any]] = None
            try:
                pending_task = asyncio.create_task(fish_audio_client.synthesize(chunks[0], speed=speed))
                for idx in range(len(chunks)):
                    if self._stop_flag.is_set() or emergency_stop.is_stopped():
                        break

                    tts_res = await pending_task
                    pending_task = None

                    if self._stop_flag.is_set() or emergency_stop.is_stopped():
                        break

                    # Prefetch next chunk concurrently while the current chunk plays
                    if idx + 1 < len(chunks):
                        pending_task = asyncio.create_task(
                            fish_audio_client.synthesize(chunks[idx + 1], speed=speed)
                        )

                    if not tts_res.success or not tts_res.audio_path:
                        last_error = tts_res.error
                        await self._emit(
                            {
                                "type": "tts_fallback",
                                "text": chunks[idx],
                                "error": last_error,
                            }
                        )
                        continue

                    await asyncio.to_thread(
                        self._play_file_blocking,
                        tts_res.audio_path,
                        settings.TTS_VOLUME,
                    )
                    played_chunks += 1

                if played_chunks == 0 and not self._stop_flag.is_set() and not emergency_stop.is_stopped():
                    # Spoken backup via Windows SAPI when Fish Audio fails
                    await asyncio.to_thread(self._windows_sapi_speak_blocking, chunks[0])

                return {
                    "spoken": played_chunks > 0,
                    "chunks_played": played_chunks,
                    "total_chunks": len(chunks),
                    "fallback_text": text if played_chunks == 0 else "",
                    "error": last_error or None,
                }
            finally:
                if pending_task is not None and not pending_task.done():
                    pending_task.cancel()
                self._is_speaking = False
                self._last_spoke_at = time.monotonic()
                await self._emit({"type": "voice_state", "state": "idle", "speaking": False})


audio_player = AudioPlayer()
