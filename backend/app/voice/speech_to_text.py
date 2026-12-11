"""Microphone capture, Voice Activity Detection (VAD), and Speech-to-Text engine."""

from __future__ import annotations

import asyncio
import io
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.ai.groq_client import GroqUnavailableError, groq_client
from app.config import logger

TARGET_SAMPLE_RATE = 16000
CHANNELS = 1
FRAME_DURATION_MS = 30
WHISPER_PROMPT = (
    "Hey Friday, open Chrome, Edge, VS Code, Notepad, Spotify, WhatsApp, Gmail, "
    "volume up, mute, brightness, lock screen, GPU, RAM, take a screenshot."
)

# Common Whisper hallucinations on low-energy ambient noise
HALLUCINATION_PHRASES = {
    "thank you",
    "thank you.",
    "thanks for watching",
    "thanks for watching.",
    "you",
    "you.",
    "bye",
    "bye.",
    "good friday, how are you? thank you.",
    "subtitles by the amara.org community",
}


def get_default_input_samplerate() -> int:
    """Query the default Windows microphone's native sample rate for glitch-free capture."""
    try:
        import sounddevice as sd

        info = sd.query_devices(kind="input")
        rate = int(info.get("default_samplerate") or 44100)
        return rate if rate >= 8000 else 44100
    except Exception:
        return 44100


def resample_pcm_int16(pcm: np.ndarray, src_rate: int, dst_rate: int = TARGET_SAMPLE_RATE) -> np.ndarray:
    """Resample 1D int16 PCM audio cleanly using numpy linear interpolation."""
    if src_rate == dst_rate or pcm.size == 0:
        return pcm.astype(np.int16)
    ratio = dst_rate / float(src_rate)
    new_len = max(1, int(round(pcm.size * ratio)))
    x_old = np.linspace(0.0, 1.0, pcm.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, new_len, endpoint=False)
    resampled = np.interp(x_new, x_old, pcm.astype(np.float32))
    return np.clip(resampled, -32768, 32767).astype(np.int16)


def enhance_speech_pcm(pcm: np.ndarray, sample_rate: int = TARGET_SAMPLE_RATE) -> np.ndarray:
    """Apply DC removal, ~85Hz high-pass fan/hum filter, and soft AGC normalization."""
    if pcm.size < 64:
        return pcm.astype(np.int16)
    x = pcm.astype(np.float32)
    # 1. Remove DC offset
    x = x - np.mean(x)

    # 2. First-order high-pass filter (~85 Hz cutoff) to remove laptop fan / desk rumble
    rc = 1.0 / (2.0 * np.pi * 85.0)
    dt = 1.0 / float(sample_rate)
    alpha = rc / (rc + dt)
    y = np.empty_like(x)
    y[0] = x[0]
    for i in range(1, x.shape[0]):
        y[i] = alpha * (y[i - 1] + x[i] - x[i - 1])

    # 3. Soft Automatic Gain Control (boost quiet speech up to 10x without clipping)
    peak = float(np.max(np.abs(y)))
    if peak > 90.0:
        target_peak = 24000.0  # ~ -2.7 dBFS
        gain = min(10.0, target_peak / peak)
        y = y * gain

    return np.clip(y, -32768.0, 32767.0).astype(np.int16)


def list_microphones() -> List[Dict[str, Any]]:
    """Return available Windows audio input devices."""
    devices: List[Dict[str, Any]] = []
    try:
        import sounddevice as sd

        for idx, dev in enumerate(sd.query_devices()):
            if dev.get("max_input_channels", 0) > 0:
                devices.append(
                    {
                        "index": idx,
                        "name": dev.get("name", f"Mic {idx}"),
                        "channels": dev.get("max_input_channels"),
                        "default_samplerate": dev.get("default_samplerate"),
                    }
                )
    except Exception as exc:
        logger.debug("Failed to enumerate microphones: %s", exc)
    return devices


def pcm_to_wav_bytes(pcm_int16: np.ndarray, sample_rate: int = TARGET_SAMPLE_RATE) -> bytes:
    """Wrap 16-bit mono PCM numpy samples into an in-memory WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_int16.tobytes())
    return buf.getvalue()


def _windows_local_stt(wav_bytes: bytes) -> str:
    """Offline Windows System.Speech fallback when Groq STT is unreachable."""
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(wav_bytes)
            tmp_path = Path(tmp.name)

        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$rec = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
            "$rec.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
            f"$rec.SetInputToWaveFile('{str(tmp_path)}'); "
            "$res = $rec.Recognize(); "
            "if ($res) { $res.Text }"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
        )
        return (proc.stdout or "").strip()
    except Exception as exc:
        logger.debug("Windows local STT fallback failed: %s", exc)
        return ""
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


class SpeechToTextEngine:
    """Transcribes speech using Groq Whisper primary and Windows offline fallback."""

    async def transcribe_audio_bytes(
        self,
        audio_bytes: bytes,
        filename: str = "utterance.wav",
        rms_hint: float = 1.0,
    ) -> Dict[str, Any]:
        if not audio_bytes or len(audio_bytes) < 1024:
            return {"text": "", "engine": "none", "error": "Audio too short"}

        text = ""
        engine = "none"
        error: Optional[str] = None

        if groq_client.is_configured():
            try:
                text = await groq_client.transcribe_audio(
                    audio_bytes,
                    filename=filename,
                    prompt=WHISPER_PROMPT,
                )
                engine = "groq_whisper"
            except GroqUnavailableError as exc:
                logger.warning("Groq STT unavailable, falling back to local Windows STT: %s", exc)
                error = str(exc)
                if filename.lower().endswith(".wav"):
                    text = await asyncio.to_thread(_windows_local_stt, audio_bytes)
                    engine = "windows_speech_fallback"
        elif filename.lower().endswith(".wav"):
            text = await asyncio.to_thread(_windows_local_stt, audio_bytes)
            engine = "windows_speech_fallback"
            error = "GROQ_API_KEY not configured"

        cleaned = text.strip()
        if cleaned.lower() in HALLUCINATION_PHRASES and rms_hint < 0.045:
            logger.debug("Filtered likely Whisper silence hallucination: %r", cleaned)
            cleaned = ""

        return {"text": cleaned, "engine": engine, "error": error}

    async def transcribe_wav_bytes(self, wav_bytes: bytes, filename: str = "utterance.wav") -> Dict[str, Any]:
        return await self.transcribe_audio_bytes(wav_bytes, filename=filename)

    async def transcribe_pcm(self, pcm_int16: np.ndarray, src_rate: int = TARGET_SAMPLE_RATE) -> Dict[str, Any]:
        rms = compute_rms(pcm_int16)
        pcm_16k = resample_pcm_int16(pcm_int16, src_rate, TARGET_SAMPLE_RATE)
        enhanced = enhance_speech_pcm(pcm_16k, TARGET_SAMPLE_RATE)
        wav_bytes = pcm_to_wav_bytes(enhanced, TARGET_SAMPLE_RATE)
        return await self.transcribe_audio_bytes(wav_bytes, filename="utterance.wav", rms_hint=rms)


def compute_rms(samples: np.ndarray) -> float:
    """Compute normalized RMS energy [0.0, 1.0] for int16 audio frame."""
    if samples.size == 0:
        return 0.0
    float_samples = samples.astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(float_samples * float_samples)))


stt_engine = SpeechToTextEngine()
