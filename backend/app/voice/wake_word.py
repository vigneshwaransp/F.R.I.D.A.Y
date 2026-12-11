"""Continuous microphone listener, VAD utterance capture, and 'Hey Friday' wake-word engine."""

from __future__ import annotations

import asyncio
from collections import deque
import difflib
import queue
import re
import threading
import time
from typing import Any, Awaitable, Callable, Dict, Optional, Tuple

import numpy as np

from app.config import logger, settings
from app.security.permissions import emergency_stop
from app.voice.audio_player import audio_player
from app.voice.speech_to_text import (
    FRAME_DURATION_MS,
    compute_rms,
    get_default_input_samplerate,
    list_microphones,
    stt_engine,
)

EventBroadcaster = Callable[[Dict[str, Any]], Awaitable[None]]
CommandHandler = Callable[[str, str], Awaitable[None]]


WAKE_VARIANTS = (
    "hey friday",
    "hi friday",
    "ok friday",
    "okay friday",
    "hello friday",
    "a friday",
)

STOP_VARIANTS = (
    "friday stop",
    "hey friday stop",
    "stop friday",
    "emergency stop",
)


def parse_wake_and_command(raw_text: str) -> Tuple[bool, bool, str]:
    """
    Analyze transcribed text for emergency stop or wake phrase.
    Returns (is_stop, is_wake, remaining_command).
    """
    normalized = re.sub(r"[^\w\s]", " ", (raw_text or "").lower())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        return False, False, ""

    for stop_phrase in STOP_VARIANTS:
        if stop_phrase in normalized:
            return True, False, ""

    for variant in WAKE_VARIANTS:
        clean_var = re.sub(r"[^\w\s]", "", variant)
        if normalized.startswith(clean_var):
            after = normalized[len(clean_var) :].strip()
            if not after:
                return False, True, ""
            pattern = re.compile(r"^\s*(?:hey|hi|ok|okay|hello|a)?[\s,]*friday[\s,.:;!-]*", re.IGNORECASE)
            cmd = pattern.sub("", raw_text).strip()
            return False, True, cmd

    if normalized == "friday" or normalized.startswith("friday "):
        pattern = re.compile(r"^\s*friday[\s,.:;!-]*", re.IGNORECASE)
        cmd = pattern.sub("", raw_text).strip()
        return False, True, cmd

    words = normalized.split()
    for idx in range(min(3, len(words))):
        ratio = difflib.SequenceMatcher(None, words[idx], "friday").ratio()
        if ratio >= 0.72:
            raw_tokens = raw_text.split()
            remainder = " ".join(raw_tokens[idx + 1 :]).strip(" ,.:;!-")
            return False, True, remainder

    return False, False, raw_text.strip()


class VoiceManager:
    """Manages native-rate mic capture, echo suppression, VAD, wake-word, and push-to-talk."""

    def __init__(self) -> None:
        self._mode: str = settings.VOICE_MODE
        self._running = False
        self._paused_for_privacy = False
        self._awake_until: float = 0.0
        self._ptt_active = False
        self._ptt_frames: list[np.ndarray] = []
        self._audio_queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=256)
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._worker_task: Optional[asyncio.Task[Any]] = None
        self._stream: Any = None
        self._sample_rate: int = get_default_input_samplerate()
        self._broadcaster: Optional[EventBroadcaster] = None
        self._on_command: Optional[CommandHandler] = None
        self._command_lock = asyncio.Lock()
        self._noise_floor: float = 0.0008
        self._current_level: float = 0.0
        self._mic_available: bool = len(list_microphones()) > 0
        self._lock = threading.Lock()

    def set_broadcaster(self, broadcaster: EventBroadcaster) -> None:
        self._broadcaster = broadcaster

    def set_command_handler(self, handler: CommandHandler) -> None:
        self._on_command = handler

    async def _emit(self, payload: Dict[str, Any]) -> None:
        if self._broadcaster:
            try:
                await self._broadcaster(payload)
            except Exception:
                pass

    def status(self) -> Dict[str, Any]:
        return {
            "mode": self._mode,
            "running": self._running,
            "privacy_muted": self._paused_for_privacy,
            "mic_available": self._mic_available,
            "sample_rate": self._sample_rate,
            "microphones": list_microphones(),
            "awake_active": time.monotonic() < self._awake_until,
            "ptt_recording": self._ptt_active,
            "audio_level": round(self._current_level, 4),
            "noise_floor": round(self._noise_floor, 4),
        }

    async def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        if self._mode != "text_only" and not self._paused_for_privacy:
            await self._ensure_stream_and_worker()

    async def stop(self) -> None:
        self._running = False
        self._stop_stream()
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        await self._emit({"type": "mic_status", **self.status()})

    async def set_mode(self, mode: str) -> Dict[str, Any]:
        valid = {"wake_word", "continuous", "push_to_talk", "text_only"}
        if mode not in valid:
            raise ValueError(f"Unsupported voice mode '{mode}'. Choose from {sorted(valid)}")
        self._mode = mode
        settings.VOICE_MODE = mode

        if mode == "text_only" or self._paused_for_privacy:
            self._stop_stream()
        else:
            await self._ensure_stream_and_worker()

        await self._emit({"type": "mic_status", **self.status()})
        return self.status()

    async def set_privacy_mute(self, muted: bool) -> Dict[str, Any]:
        self._paused_for_privacy = bool(muted)
        if self._paused_for_privacy or self._mode == "text_only":
            self._stop_stream()
        else:
            await self._ensure_stream_and_worker()
        await self._emit({"type": "mic_status", **self.status()})
        return self.status()

    def start_push_to_talk(self) -> Dict[str, Any]:
        if self._paused_for_privacy:
            return {"recording": False, "error": "Microphone privacy mute is enabled."}
        with self._lock:
            self._ptt_frames.clear()
            self._ptt_active = True
        if self._stream is None:
            self._start_stream()
        return {"recording": True}

    async def stop_push_to_talk(self) -> Dict[str, Any]:
        with self._lock:
            self._ptt_active = False
            frames = list(self._ptt_frames)
            self._ptt_frames.clear()

        if not frames:
            return {"text": "", "submitted": False}

        pcm = np.concatenate(frames)
        stt = await stt_engine.transcribe_pcm(pcm, src_rate=self._sample_rate)
        text = stt.get("text", "").strip()
        if text:
            await self._handle_transcribed_utterance(text, source="push_to_talk")
        return {"text": text, "engine": stt.get("engine"), "submitted": bool(text)}

    def _start_stream(self) -> bool:
        if self._stream is not None:
            return True
        if not list_microphones():
            self._mic_available = False
            return False
        try:
            import sounddevice as sd

            self._sample_rate = get_default_input_samplerate()
            block_samples = int(self._sample_rate * FRAME_DURATION_MS / 1000)

            def audio_callback(indata: np.ndarray, frames: int, time_info: Any, status_flags: Any) -> None:
                mono = indata[:, 0].copy()
                if self._ptt_active:
                    with self._lock:
                        self._ptt_frames.append(mono)
                try:
                    self._audio_queue.put_nowait(mono)
                except queue.Full:
                    try:
                        self._audio_queue.get_nowait()
                        self._audio_queue.put_nowait(mono)
                    except queue.Empty:
                        pass

            self._stream = sd.InputStream(
                samplerate=self._sample_rate,
                channels=1,
                dtype="int16",
                blocksize=block_samples,
                callback=audio_callback,
            )
            self._stream.start()
            self._mic_available = True
            return True
        except Exception as exc:
            logger.warning("Failed to start microphone InputStream: %s", exc)
            self._stream = None
            self._mic_available = False
            return False

    def _stop_stream(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        self._current_level = 0.0

    async def _ensure_stream_and_worker(self) -> None:
        if not self._loop:
            self._loop = asyncio.get_running_loop()
        if self._mode != "text_only" and not self._paused_for_privacy:
            self._start_stream()
        if not self._running:
            self._running = True
            self._worker_task = asyncio.create_task(self._vad_loop())

    def _drain_queue(self) -> None:
        while not self._audio_queue.empty():
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

    async def _vad_loop(self) -> None:
        """Listen for speech frames using pre-roll ring buffer, adaptive VAD, and echo gating."""
        pre_roll: deque[np.ndarray] = deque(maxlen=14)  # ~420ms pre-roll prevents clipped starts
        speech_frames: list[np.ndarray] = []
        in_speech = False
        silence_frames = 0
        max_speech_frames = int(14.0 * 1000 / FRAME_DURATION_MS)
        end_silence_frames = 32  # ~960ms natural pause hang-time
        last_level_emit = 0.0

        while self._running:
            if self._mode in ("text_only", "push_to_talk") or self._paused_for_privacy or self._stream is None:
                await asyncio.sleep(0.2)
                continue

            # Echo gate: ignore speaker output while FRIDAY speaks or during cooldown
            if audio_player.in_echo_cooldown:
                in_speech = False
                speech_frames = []
                pre_roll.clear()
                silence_frames = 0
                self._drain_queue()
                await asyncio.sleep(0.08)
                continue

            try:
                frame = self._audio_queue.get_nowait()
            except queue.Empty:
                await asyncio.sleep(0.02)
                continue

            rms = compute_rms(frame)
            self._current_level = min(1.0, rms * 8.0)

            now = time.monotonic()
            if now - last_level_emit > 0.12:
                last_level_emit = now
                await self._emit(
                    {
                        "type": "audio_level",
                        "level": round(self._current_level, 3),
                        "listening": in_speech or self._mode == "continuous",
                    }
                )

            if not in_speech:
                pre_roll.append(frame)
                self._noise_floor = 0.96 * self._noise_floor + 0.04 * rms
            threshold = max(0.0045, self._noise_floor * 4.0)

            if rms >= threshold:
                if not in_speech:
                    in_speech = True
                    speech_frames = list(pre_roll)
                    silence_frames = 0
                speech_frames.append(frame)
                silence_frames = 0
                if len(speech_frames) >= max_speech_frames:
                    await self._finalize_vad_utterance(speech_frames)
                    in_speech = False
                    speech_frames = []
                    pre_roll.clear()
            elif in_speech:
                speech_frames.append(frame)
                silence_frames += 1
                if silence_frames >= end_silence_frames:
                    if len(speech_frames) >= 16:  # >= 480ms including pre-roll
                        await self._finalize_vad_utterance(speech_frames)
                    in_speech = False
                    speech_frames = []
                    pre_roll.clear()
                    silence_frames = 0

    async def _finalize_vad_utterance(self, frames: list[np.ndarray]) -> None:
        pcm = np.concatenate(frames)
        stt = await stt_engine.transcribe_pcm(pcm, src_rate=self._sample_rate)
        text = stt.get("text", "").strip()
        if not text:
            return
        await self._handle_transcribed_utterance(text, source=self._mode)

    async def process_uploaded_audio(
        self,
        audio_bytes: bytes,
        filename: str = "browser_mic.webm",
        source: str = "browser_mic",
    ) -> Dict[str, Any]:
        """Process audio captured by the frontend browser microphone."""
        stt = await stt_engine.transcribe_audio_bytes(audio_bytes, filename=filename)
        text = stt.get("text", "").strip()
        if text:
            await self._handle_transcribed_utterance(text, source=source)
        return {"text": text, "engine": stt.get("engine"), "error": stt.get("error")}

    async def _handle_transcribed_utterance(self, text: str, source: str) -> None:
        """Apply wake-word / emergency-stop rules and dispatch recognized commands sequentially."""
        is_stop, is_wake, command = parse_wake_and_command(text)

        if is_stop:
            res = emergency_stop.trigger_stop()
            await audio_player.interrupt()
            await self._emit({"type": "emergency_stop", "transcript": text, **res})
            return

        async with self._command_lock:
            if source == "wake_word":
                now = time.monotonic()
                if is_wake:
                    if not command:
                        self._awake_until = now + 15.0
                        await self._emit(
                            {
                                "type": "wake_triggered",
                                "transcript": text,
                                "reply": "Yes, I'm listening.",
                            }
                        )
                        await audio_player.speak("Yes, I'm listening.")
                        return
                    self._awake_until = now + 15.0
                    if self._on_command:
                        await self._on_command(command, "voice")
                    self._awake_until = 0.0
                    return

                if now < self._awake_until:
                    self._awake_until = 0.0
                    if self._on_command:
                        await self._on_command(text, "voice")
                return

            if self._on_command:
                await self._on_command(command or text, "voice")


voice_manager = VoiceManager()
