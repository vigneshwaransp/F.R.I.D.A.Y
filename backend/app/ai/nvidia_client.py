"""NVIDIA NIM AI Brain client: OpenAI-compatible streaming chat, tool calling, and vision."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional

import httpx

from app.ai.groq_client import LLMResponse, ToolCallRequest
from app.config import is_real_key, logger, settings


class NvidiaUnavailableError(RuntimeError):
    """Raised when NVIDIA NIM API is unconfigured, unreachable, or fails after retries."""


class NvidiaClient:
    """Async streaming & tool-calling client for NVIDIA NIM (integrate.api.nvidia.com)."""

    def __init__(self) -> None:
        self._http_client: Optional[httpx.AsyncClient] = None

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0, connect=8.0),
                limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            )
        return self._http_client

    async def close(self) -> None:
        if self._http_client is not None and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def is_configured(self) -> bool:
        return is_real_key(settings.NVIDIA_API_KEY)

    def _headers(self) -> Dict[str, str]:
        api_key = (settings.NVIDIA_API_KEY or "").strip()
        if not is_real_key(api_key):
            raise NvidiaUnavailableError("NVIDIA_API_KEY is not configured in backend/.env.")
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        }

    async def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: str = "auto",
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
        on_token: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> LLMResponse:
        """Stream chat completion with tool calling and automatic model fallback."""
        headers = self._headers()
        target_model = model or settings.NVIDIA_MODEL
        url = f"{settings.NVIDIA_BASE_URL.rstrip('/')}/chat/completions"
        start = time.monotonic()
        last_error: Optional[Exception] = None

        for attempt in range(3):
            try:
                payload: Dict[str, Any] = {
                    "model": target_model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "stream": True,
                }
                if tools:
                    payload["tools"] = tools
                    payload["tool_choice"] = tool_choice

                full_content: List[str] = []
                tool_accum: Dict[int, Dict[str, str]] = {}

                client = self._get_http_client()
                async with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code in (429, 500, 502, 503, 504):
                        body = (await resp.aread()).decode("utf-8", errors="ignore")
                        last_error = NvidiaUnavailableError(f"NVIDIA HTTP {resp.status_code}: {body[:200]}")
                        if target_model == "nvidia/nemotron-3.5-lightning-30b-a3b":
                            target_model = "minimaxai/minimax-m3.1-flash"
                        await asyncio.sleep(0.4 * (attempt + 1))
                        continue

                    if resp.status_code >= 400:
                        body = (await resp.aread()).decode("utf-8", errors="ignore")
                        raise NvidiaUnavailableError(f"NVIDIA API error ({resp.status_code}): {body[:240]}")

                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}

                        content_tok = delta.get("content")
                        if content_tok:
                            full_content.append(content_tok)
                            if on_token:
                                await on_token(content_tok)

                        tc_list = delta.get("tool_calls") or []
                        for tc in tc_list:
                            idx = int(tc.get("index") or 0)
                            entry = tool_accum.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                            if tc.get("id"):
                                entry["id"] = str(tc["id"])
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                entry["name"] += str(fn["name"])
                            if fn.get("arguments"):
                                entry["arguments"] += str(fn["arguments"])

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

            except NvidiaUnavailableError:
                raise
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(1.0 * (attempt + 1))
                else:
                    raise NvidiaUnavailableError(f"NVIDIA NIM connection failed: {exc}") from exc
            except Exception as exc:
                raise NvidiaUnavailableError(f"NVIDIA NIM request failed: {exc}") from exc

        raise NvidiaUnavailableError(f"NVIDIA NIM failed after retries: {last_error}")

    async def analyze_image(
        self,
        image_path: str | Path,
        prompt: str,
        model: Optional[str] = None,
    ) -> str:
        """Analyze a screenshot using NVIDIA's multimodal vision model."""
        headers = self._headers()
        headers["Accept"] = "application/json"
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Screenshot not found: {path}")

        b64 = base64.b64encode(path.read_bytes()).decode("ascii")
        ext = path.suffix.lower().lstrip(".") or "png"
        mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
        data_uri = f"data:{mime};base64,{b64}"

        target_model = model or settings.NVIDIA_VISION_MODEL
        url = f"{settings.NVIDIA_BASE_URL.rstrip('/')}/chat/completions"

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(
                    url,
                    headers=headers,
                    json={
                        "model": target_model,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {"type": "image_url", "image_url": {"url": data_uri}},
                                ],
                            }
                        ],
                        "temperature": 0.2,
                        "max_tokens": 1024,
                    },
                )
                if resp.status_code >= 400:
                    raise NvidiaUnavailableError(f"NVIDIA Vision HTTP {resp.status_code}: {resp.text[:200]}")
                return (resp.json()["choices"][0]["message"]["content"] or "").strip()
        except Exception as exc:
            raise NvidiaUnavailableError(f"NVIDIA vision analysis failed: {exc}") from exc

    async def test_connection(self) -> Dict[str, Any]:
        """Verify NVIDIA NIM API connectivity safely."""
        if not self.is_configured():
            return {
                "connected": False,
                "configured": False,
                "model": settings.NVIDIA_MODEL,
                "error": "NVIDIA_API_KEY is missing.",
            }
        start = time.monotonic()
        try:
            headers = self._headers()
            headers["Accept"] = "application/json"
            url = f"{settings.NVIDIA_BASE_URL.rstrip('/')}/chat/completions"
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    url,
                    headers=headers,
                    json={
                        "model": settings.NVIDIA_MODEL,
                        "messages": [{"role": "user", "content": "Reply with OK."}],
                        "max_tokens": 16,
                        "temperature": 0.0,
                    },
                )
            latency_ms = int((time.monotonic() - start) * 1000)
            if resp.status_code >= 400:
                return {
                    "connected": False,
                    "configured": True,
                    "model": settings.NVIDIA_MODEL,
                    "error": f"HTTP {resp.status_code}: {resp.text[:200]}",
                }
            reply = (resp.json()["choices"][0]["message"]["content"] or "").strip()
            return {
                "connected": True,
                "configured": True,
                "model": settings.NVIDIA_MODEL,
                "latency_ms": latency_ms,
                "sample_reply": reply,
            }
        except Exception as exc:
            return {
                "connected": False,
                "configured": True,
                "model": settings.NVIDIA_MODEL,
                "error": str(exc),
            }


nvidia_client = NvidiaClient()
