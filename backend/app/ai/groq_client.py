"""Groq AI Brain client: streaming LLM chat, tool calling, vision analysis, and Whisper STT."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional

from groq import APIConnectionError, APIStatusError, AsyncGroq, RateLimitError

from app.config import is_real_key, logger, settings


class GroqUnavailableError(RuntimeError):
    """Raised when Groq API is unconfigured, unreachable, or fails after retries."""


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: Dict[str, Any]
    raw_arguments: str


@dataclass
class LLMResponse:
    content: str
    tool_calls: List[ToolCallRequest] = field(default_factory=list)
    model: str = ""
    latency_ms: int = 0


class GroqClient:
    """Async wrapper over the official Groq Python SDK with retries and streaming."""

    def __init__(self) -> None:
        self._client: Optional[AsyncGroq] = None
        self._cached_key: str = ""

    def _get_client(self) -> AsyncGroq:
        api_key = (settings.GROQ_API_KEY or "").strip()
        if not is_real_key(api_key):
            raise GroqUnavailableError(
                "GROQ_API_KEY is not configured in backend/.env."
            )
        if self._client is None or self._cached_key != api_key:
            self._client = AsyncGroq(api_key=api_key, timeout=45.0, max_retries=0)
            self._cached_key = api_key
        return self._client

    def is_configured(self) -> bool:
        return is_real_key(settings.GROQ_API_KEY)

    async def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: str = "auto",
        model: Optional[str] = None,
        temperature: float = 0.35,
        max_tokens: int = 2048,
        on_token: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> LLMResponse:
        """Stream a chat completion with optional tool calling and retry backoff."""
        client = self._get_client()
        target_model = model or settings.GROQ_MODEL
        start = time.monotonic()
        last_error: Optional[Exception] = None

        for attempt in range(3):
            try:
                kwargs: Dict[str, Any] = {
                    "model": target_model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "stream": True,
                }
                if tools:
                    kwargs["tools"] = tools
                    kwargs["tool_choice"] = tool_choice

                stream = await client.chat.completions.create(**kwargs)

                full_content: List[str] = []
                tool_accum: Dict[int, Dict[str, str]] = {}

                async for chunk in stream:
                    if not chunk.choices:
                        continue
                    delta = chunk.choices[0].delta
                    if getattr(delta, "content", None):
                        token = delta.content
                        full_content.append(token)
                        if on_token:
                            await on_token(token)

                    if getattr(delta, "tool_calls", None):
                        for tc in delta.tool_calls:
                            idx = tc.index if tc.index is not None else 0
                            entry = tool_accum.setdefault(
                                idx, {"id": "", "name": "", "arguments": ""}
                            )
                            if tc.id:
                                entry["id"] = tc.id
                            if tc.function:
                                if tc.function.name:
                                    entry["name"] += tc.function.name
                                if tc.function.arguments:
                                    entry["arguments"] += tc.function.arguments

                parsed_tools: List[ToolCallRequest] = []
                for idx in sorted(tool_accum.keys()):
                    raw = tool_accum[idx]
                    raw_args = raw["arguments"].strip() or "{}"
                    try:
                        args_dict = json.loads(raw_args)
                        if not isinstance(args_dict, dict):
                            args_dict = {"value": args_dict}
                    except json.JSONDecodeError:
                        args_dict = {"_raw": raw_args}
                    parsed_tools.append(
                        ToolCallRequest(
                            id=raw["id"] or f"call_{idx}",
                            name=raw["name"],
                            arguments=args_dict,
                            raw_arguments=raw_args,
                        )
                    )

                latency_ms = int((time.monotonic() - start) * 1000)
                return LLMResponse(
                    content="".join(full_content),
                    tool_calls=parsed_tools,
                    model=target_model,
                    latency_ms=latency_ms,
                )

            except RateLimitError as exc:
                last_error = exc
                wait = 1.2 * (attempt + 1)
                logger.warning("Groq rate limit on %s (attempt %d/3), retrying in %.1fs", target_model, attempt + 1, wait)
                if attempt == 1 and target_model == "openai/gpt-oss-120b":
                    target_model = "openai/gpt-oss-20b"
                    logger.info("Switching fallback model to %s due to rate limit.", target_model)
                await asyncio.sleep(wait)
            except APIConnectionError as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(1.0 * (attempt + 1))
                else:
                    raise GroqUnavailableError(f"Groq network connection failed: {exc}") from exc
            except APIStatusError as exc:
                last_error = exc
                if exc.status_code >= 500 and attempt < 2:
                    await asyncio.sleep(1.0 * (attempt + 1))
                else:
                    raise GroqUnavailableError(
                        f"Groq API error ({exc.status_code}): {exc.message}"
                    ) from exc
            except Exception as exc:
                raise GroqUnavailableError(f"Groq request failed: {exc}") from exc

        raise GroqUnavailableError(f"Groq failed after retries: {last_error}")

    async def analyze_image(
        self,
        image_path: str | Path,
        prompt: str,
        model: Optional[str] = None,
    ) -> str:
        """Analyze a screenshot or image file using Groq's vision-capable model."""
        client = self._get_client()
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Screenshot not found: {path}")

        raw_bytes = path.read_bytes()
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        ext = path.suffix.lower().lstrip(".") or "png"
        mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
        data_uri = f"data:{mime};base64,{b64}"

        target_model = model or settings.GROQ_VISION_MODEL
        try:
            resp = await client.chat.completions.create(
                model=target_model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": data_uri}},
                        ],
                    }
                ],
                temperature=0.2,
                max_tokens=1024,
            )
            return (resp.choices[0].message.content or "").strip()
        except Exception as exc:
            raise GroqUnavailableError(f"Groq vision analysis failed: {exc}") from exc

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        language: str = "en",
        prompt: Optional[str] = None,
    ) -> str:
        """Transcribe spoken audio bytes using Groq Whisper STT."""
        client = self._get_client()
        try:
            kwargs: Dict[str, Any] = {
                "file": (filename, audio_bytes),
                "model": settings.GROQ_STT_MODEL,
                "language": language,
                "response_format": "text",
                "temperature": 0.0,
            }
            if prompt:
                kwargs["prompt"] = prompt
            result = await client.audio.transcriptions.create(**kwargs)
            if isinstance(result, str):
                return result.strip()
            return getattr(result, "text", "").strip()
        except Exception as exc:
            raise GroqUnavailableError(f"Groq Whisper transcription failed: {exc}") from exc

    async def test_connection(self) -> Dict[str, Any]:
        """Verify Groq API connectivity and credentials without logging secrets."""
        if not self.is_configured():
            return {
                "connected": False,
                "configured": False,
                "model": settings.GROQ_MODEL,
                "error": "GROQ_API_KEY is missing or still set to placeholder.",
            }
        start = time.monotonic()
        try:
            client = self._get_client()
            resp = await client.chat.completions.create(
                model=settings.GROQ_MODEL,
                messages=[{"role": "user", "content": "Reply with OK."}],
                max_tokens=8,
                temperature=0.0,
            )
            latency_ms = int((time.monotonic() - start) * 1000)
            reply = (resp.choices[0].message.content or "").strip()
            return {
                "connected": True,
                "configured": True,
                "model": settings.GROQ_MODEL,
                "latency_ms": latency_ms,
                "sample_reply": reply,
            }
        except Exception as exc:
            return {
                "connected": False,
                "configured": True,
                "model": settings.GROQ_MODEL,
                "error": str(exc),
            }


groq_client = GroqClient()
