"""Mouse movement, click, double-click, right-click, and scroll automation."""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

import pyautogui

from app.automation.windows_control import get_active_window
from app.security.permissions import emergency_stop


def move_mouse(x: int, y: int, duration: float = 0.25) -> Dict[str, Any]:
    emergency_stop.check_or_raise()
    try:
        pyautogui.moveTo(int(x), int(y), duration=max(0.0, min(2.0, duration)))
        pos = pyautogui.position()
        return {"success": True, "x": pos.x, "y": pos.y}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def click_mouse(
    x: Optional[int] = None,
    y: Optional[int] = None,
    button: str = "left",
    clicks: int = 1,
) -> Dict[str, Any]:
    emergency_stop.check_or_raise()
    btn = button.lower() if button.lower() in ("left", "right", "middle") else "left"
    try:
        if x is not None and y is not None:
            tx, ty = int(x), int(y)
            if tx <= 5 and ty <= 5:
                return {
                    "success": False,
                    "error": "Refused near-(0,0) corner click. Use browser_action click_text or inspect_ui for exact coordinates.",
                }
            pyautogui.click(x=tx, y=ty, clicks=max(1, min(3, clicks)), button=btn)
        else:
            pyautogui.click(clicks=max(1, min(3, clicks)), button=btn)
        time.sleep(0.2)
        pos = pyautogui.position()
        return {
            "success": True,
            "x": pos.x,
            "y": pos.y,
            "button": btn,
            "clicks": clicks,
            "active_window": get_active_window().get("title", ""),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def scroll_mouse(amount: int = 400, direction: str = "down") -> Dict[str, Any]:
    emergency_stop.check_or_raise()
    try:
        clicks = abs(int(amount))
        if direction.lower() == "down":
            clicks = -clicks
        pyautogui.scroll(clicks)
        return {"success": True, "direction": direction, "amount": abs(int(amount))}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
