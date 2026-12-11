"""Fish Audio TTS client for FRIDAY's primary speaking voice."""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.config import is_real_key, logger, settings


@dataclass
class TTSResult:
    success: bool
    audio_path: Optional[Path] = None
    cached: bool = False
    latency_ms: int = 0
    error: str = ""
    fallback_text: str = ""


def _clean_text_for_speech(text: str) -> str:
    """Strip markdown artifacts so spoken speech sounds natural."""
    cleaned = re.sub(r"```[\s\S]*?```", " Code block omitted. ", text)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[*_#>~]+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def split_speech_chunks(
    text: str,
    max_chars: int = 320,
    first_chunk_max: Optional[int] = None,
) -> List[str]:
    """Split long text into natural sentence chunks for fast first-byte TTS playback."""
    cleaned = _clean_text_for_speech(text)
    if not cleaned:
        return []
    first_limit = first_chunk_max if first_chunk_max is not None else max_chars
    if len(cleaned) <= first_limit:
        return [cleaned]

    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: List[str] = []
    current = ""
    for sentence in sentences:
        if not sentence:
            continue
        limit = first_limit if not chunks else max_chars
        if len(current) + len(sentence) + 1 <= limit:
            current = f"{current} {sentence}".strip()
        else:
            if current:
                chunks.append(current)
                limit = max_chars
            if len(sentence) <= limit:
                current = sentence
            else:
                words = sentence.split()
                buf = ""
                for w in words:
                    cur_lim = first_limit if not chunks else max_chars
                    if len(buf) + len(w) + 1 <= cur_lim:
                        buf = f"{buf} {w}".strip()
                    else:
                        if buf:
                            chunks.append(buf)
                        buf = w
                current = buf
    if current:
        chunks.append(current)
    return chunks


class FishAudioClient:
    """Client for Fish Audio /v1/tts endpoint using s3-pro and the configured Friday voice."""

    def __init__(self) -> None:
        self._sticky_free_tier: bool = False
        self._sticky_no_ref: bool = False
        self._http_client: Optional[httpx.AsyncClient] = None

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(12.0, connect=5.0),
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=6),
            )
        return self._http_client

    async def close(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def is_configured(self) -> bool:
        return is_real_key(settings.FISH_AUDIO_API_KEY)

    def _cache_path(self, text: str, speed: float, audio_format: str = "mp3") -> Path:
        key_str = f"{settings.FISH_AUDIO_VOICE_ID}|{settings.FISH_AUDIO_MODEL}|{speed:.2f}|{text}"
        digest = hashlib.sha256(key_str.encode("utf-8")).hexdigest()[:24]
        return settings.audio_cache_dir / f"friday_{digest}.{audio_format}"

    async def synthesize(
        self,
        text: str,
        speed: Optional[float] = None,
        audio_format: str = "mp3",
        use_cache: bool = True,
    ) -> TTSResult:
        """Synthesize speech via Fish Audio API, caching audio and falling back gracefully."""
        cleaned = _clean_text_for_speech(text)
        if not cleaned:
            return TTSResult(success=False, error="Empty text", fallback_text=text)

        if not self.is_configured():
            return TTSResult(
                success=False,
                error="FISH_AUDIO_API_KEY is not configured in backend/.env.",
                fallback_text=text,
            )

        effective_speed = float(speed if speed is not None else settings.TTS_SPEED)
        effective_speed = max(0.5, min(2.0, effective_speed))
        cache_file = self._cache_path(cleaned, effective_speed, audio_format)

        if use_cache and cache_file.exists() and cache_file.stat().st_size > 256:
            return TTSResult(
                success=True,
                audio_path=cache_file,
                cached=True,
                latency_ms=0,
                fallback_text=text,
            )

        attempts: List[tuple[str, Optional[str]]] = []
        if not self._sticky_free_tier:
            attempts.append((settings.FISH_AUDIO_MODEL, settings.FISH_AUDIO_VOICE_ID))
        if not self._sticky_no_ref and settings.FISH_AUDIO_MODEL != "s2.1-pro-free":
            attempts.append(("s2.1-pro-free", settings.FISH_AUDIO_VOICE_ID))
        attempts.append(("s2.1-pro-free", None))

        start = time.monotonic()
        last_err = ""
        try:
            client = self._get_http_client()
            for active_model, active_voice in attempts:
                headers = {
                    "Authorization": f"Bearer {settings.FISH_AUDIO_API_KEY.strip()}",
                    "Content-Type": "application/json",
                    "model": active_model,
                }

                payload: Dict[str, Any] = {
                    "text": cleaned,
                    "format": audio_format,
                    "prosody": {"speed": effective_speed, "volume": 0},
                }
                if active_voice:
                    payload["reference_id"] = active_voice

                resp = await client.post(
                    settings.FISH_AUDIO_ENDPOINT,
                    headers=headers,
                    json=payload,
                )

                # Retry once without prosody if provider rejects optional prosody field
                if resp.status_code in (400, 422):
                    fallback_payload: Dict[str, Any] = {
                        "text": cleaned,
                        "format": audio_format,
                    }
                    if active_voice:
                        fallback_payload["reference_id"] = active_voice
                    resp = await client.post(
                        settings.FISH_AUDIO_ENDPOINT,
                        headers=headers,
                        json=fallback_payload,
                    )

                if resp.status_code == 200 and resp.content:
                    cache_file.write_bytes(resp.content)
                    latency_ms = int((time.monotonic() - start) * 1000)
                    fallback_note = ""
                    if active_model != settings.FISH_AUDIO_MODEL:
                        self._sticky_free_tier = True
                    if active_voice is None:
                        self._sticky_no_ref = True
                    if active_model != settings.FISH_AUDIO_MODEL or active_voice != settings.FISH_AUDIO_VOICE_ID:
                        fallback_note = (
                            f"Synthesized via free fallback ({active_model}"
                            f"{', default voice' if not active_voice else ''}) because {settings.FISH_AUDIO_MODEL} returned 402 credits limit."
                        )
                        logger.info(fallback_note)
                    return TTSResult(
                        success=True,
                        audio_path=cache_file,
                        cached=False,
                        latency_ms=latency_ms,
                        fallback_text=text,
                        error=fallback_note,
                    )

                last_err = f"Fish Audio HTTP {resp.status_code} ({active_model}): {resp.text[:250]}"
                logger.warning(last_err)
                if resp.status_code != 402:
                    break

            return TTSResult(success=False, error=last_err, fallback_text=text)

        except Exception as exc:
            err_msg = f"Fish Audio connection failed: {exc}"
            logger.warning(err_msg)
            return TTSResult(success=False, error=err_msg, fallback_text=text)

    async def test_connection(self) -> Dict[str, Any]:
        """Test Fish Audio TTS connectivity using the configured Friday voice."""
        if not self.is_configured():
            return {
                "connected": False,
                "configured": False,
                "model": settings.FISH_AUDIO_MODEL,
                "voice_id": settings.FISH_AUDIO_VOICE_ID,
                "error": "FISH_AUDIO_API_KEY is missing or still set to placeholder.",
            }
        result = await self.synthesize(
            "Hello! Welcome back. How can I help you today?",
            use_cache=False,
        )
        return {
            "connected": result.success,
            "configured": True,
            "model": settings.FISH_AUDIO_MODEL,
            "voice_id": settings.FISH_AUDIO_VOICE_ID,
            "latency_ms": result.latency_ms,
            "error": result.error or None,
        }


fish_audio_client = FishAudioClient()
