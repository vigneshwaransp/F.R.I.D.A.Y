"""Keyboard typing and hotkey automation via PyAutoGUI and Windows clipboard."""

from __future__ import annotations

import subprocess
import time
from typing import Any, Dict, List

import pyautogui

from app.automation.windows_control import get_active_window
from app.security.permissions import emergency_stop

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.04


def type_text(text: str, press_enter: bool = False, use_clipboard: bool = True) -> Dict[str, Any]:
    """Type text into the currently focused Windows window and verify target window."""
    emergency_stop.check_or_raise()
    if text is None:
        return {"success": False, "error": "No text provided."}

    try:
        if use_clipboard and ("\n" in text or len(text) > 40 or not text.isascii()):
            # Set Windows clipboard reliably via PowerShell Set-Clipboard and paste with Ctrl+V
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
                input=text,
                text=True,
                check=True,
                timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
            )
            time.sleep(0.08)
            pyautogui.hotkey("ctrl", "v")
        else:
            pyautogui.write(text, interval=0.015)

        if press_enter:
            pyautogui.press("enter")

        time.sleep(0.15)
        active = get_active_window()
        return {
            "success": True,
            "typed_length": len(text),
            "active_window": active.get("title", ""),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def press_hotkey(keys: List[str]) -> Dict[str, Any]:
    """Press a keyboard shortcut combination like ['ctrl', 'shift', 's']."""
    emergency_stop.check_or_raise()
    cleaned = [k.strip().lower() for k in keys if k and k.strip()]
    if not cleaned:
        return {"success": False, "error": "No keys provided."}
    try:
        pyautogui.hotkey(*cleaned)
        time.sleep(0.15)
        return {
            "success": True,
            "keys": cleaned,
            "active_window": get_active_window().get("title", ""),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def press_key(key: str, presses: int = 1) -> Dict[str, Any]:
    """Press a single key (e.g. 'enter', 'tab', 'escape', 'space')."""
    emergency_stop.check_or_raise()
    try:
        pyautogui.press(key.strip().lower(), presses=max(1, min(20, presses)))
        return {"success": True, "key": key, "presses": presses}
    except Exception as exc:
        return {"success": False, "error": str(exc)}
