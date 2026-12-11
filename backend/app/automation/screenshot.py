"""Screen capture and vision-powered desktop awareness."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import mss
from PIL import Image, ImageGrab

from app.ai.groq_client import GroqUnavailableError, groq_client
from app.ai.nvidia_client import NvidiaUnavailableError, nvidia_client
from app.automation.windows_control import get_active_window, list_open_windows
from app.config import settings


def capture_screenshot(monitor_index: int = 1) -> Dict[str, Any]:
    """Capture the Windows desktop screen if screen awareness is authorized."""
    if not settings.SCREEN_AWARENESS_AUTHORIZED:
        return {
            "success": False,
            "error": "Screen awareness is disabled by user privacy settings.",
        }

    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    out_path = settings.screenshots_dir / f"friday_screen_{ts}.png"

    try:
        img: Image.Image
        try:
            with mss.MSS() as sct:
                monitors = sct.monitors
                idx = monitor_index if 0 <= monitor_index < len(monitors) else 1
                shot = sct.grab(monitors[idx])
                img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        except Exception:
            img = ImageGrab.grab()

        # Downscale slightly if > 1920px wide for fast vision upload while preserving crisp text
        if img.width > 1920:
            ratio = 1920 / img.width
            img = img.resize((1920, int(img.height * ratio)), Image.Resampling.LANCZOS)
        img.save(out_path, format="PNG", optimize=True)

        return {
            "success": True,
            "path": str(out_path),
            "filename": out_path.name,
            "width": img.width,
            "height": img.height,
        }
    except Exception as exc:
        return {"success": False, "error": f"Screenshot capture failed: {exc}"}


async def analyze_screen(question: str = "Describe what is currently displayed on the screen, visible windows, and any errors.") -> Dict[str, Any]:
    """Capture a screenshot and analyze it with Groq's vision model + window metadata."""
    cap = capture_screenshot()
    if not cap.get("success"):
        return cap

    active = get_active_window()
    open_windows = list_open_windows(limit=12)
    window_summary = ", ".join(w["title"] for w in open_windows[:8]) or "None detected"

    prompt = (
        f"You are FRIDAY, an intelligent Windows 11 desktop assistant.\n"
        f"Active foreground window: {active.get('title', 'Unknown')}\n"
        f"Visible windows: {window_summary}\n\n"
        f"User request: {question}\n\n"
        "Inspect the screenshot carefully. Identify the visible applications, key UI elements, "
        "any visible errors or code issues, and give a concise, accurate explanation."
    )

    try:
        if settings.LLM_PROVIDER.lower() == "nvidia" and nvidia_client.is_configured():
            try:
                analysis = await nvidia_client.analyze_image(Path(cap["path"]), prompt)
            except NvidiaUnavailableError:
                analysis = await groq_client.analyze_image(Path(cap["path"]), prompt)
        else:
            analysis = await groq_client.analyze_image(Path(cap["path"]), prompt)
        return {
            "success": True,
            "screenshot_path": cap["path"],
            "screenshot_url": f"/api/screenshots/{cap['filename']}",
            "active_window": active.get("title", ""),
            "visible_windows": [w["title"] for w in open_windows],
            "analysis": analysis,
        }
    except (NvidiaUnavailableError, GroqUnavailableError) as exc:
        return {
            "success": True,
            "screenshot_path": cap["path"],
            "screenshot_url": f"/api/screenshots/{cap['filename']}",
            "active_window": active.get("title", ""),
            "visible_windows": [w["title"] for w in open_windows],
            "analysis": (
                f"Screenshot captured at {cap['path']}, but Groq Vision analysis is currently unavailable ({exc}). "
                f"Active window is '{active.get('title', 'Unknown')}'. Visible windows: {window_summary}."
            ),
            "vision_error": str(exc),
        }
