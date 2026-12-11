"""Windows 11 window management, process control, and UI Automation (UIA) inspection."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import psutil
import pygetwindow as gw

from app.config import logger


def list_open_windows(limit: int = 30) -> List[Dict[str, Any]]:
    """List visible top-level Windows 11 application windows."""
    windows: List[Dict[str, Any]] = []
    try:
        active = gw.getActiveWindow()
        active_title = active.title if active else ""
        for w in gw.getAllWindows():
            title = (w.title or "").strip()
            if not title or not w.visible:
                continue
            if w.width <= 0 or w.height <= 0:
                continue
            windows.append(
                {
                    "title": title,
                    "left": w.left,
                    "top": w.top,
                    "width": w.width,
                    "height": w.height,
                    "is_active": title == active_title,
                    "minimized": bool(w.isMinimized),
                    "maximized": bool(w.isMaximized),
                }
            )
            if len(windows) >= limit:
                break
    except Exception as exc:
        logger.debug("Error listing windows: %s", exc)
    return windows


def get_active_window() -> Dict[str, Any]:
    """Return metadata about the currently focused foreground window."""
    try:
        w = gw.getActiveWindow()
        if not w:
            return {"title": "", "found": False}
        return {
            "found": True,
            "title": (w.title or "").strip(),
            "left": w.left,
            "top": w.top,
            "width": w.width,
            "height": w.height,
            "minimized": bool(w.isMinimized),
            "maximized": bool(w.isMaximized),
        }
    except Exception as exc:
        return {"found": False, "title": "", "error": str(exc)}


def _find_window(query: str) -> Optional[Any]:
    q = (query or "").strip().lower()
    if not q:
        return None
    for w in gw.getAllWindows():
        title = (w.title or "").strip()
        if title and q in title.lower():
            return w
    return None


def focus_window(query: str) -> Dict[str, Any]:
    """Bring a window matching `query` to the foreground and verify activation."""
    w = _find_window(query)
    if not w:
        return {"success": False, "error": f"No open window matching '{query}'."}
    try:
        if w.isMinimized:
            w.restore()
        w.activate()
        time.sleep(0.35)
        active = get_active_window()
        return {
            "success": True,
            "title": w.title,
            "active_window": active.get("title", ""),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def minimize_window(query: str) -> Dict[str, Any]:
    w = _find_window(query)
    if not w:
        return {"success": False, "error": f"No open window matching '{query}'."}
    try:
        w.minimize()
        return {"success": True, "title": w.title, "minimized": True}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def maximize_window(query: str) -> Dict[str, Any]:
    w = _find_window(query)
    if not w:
        return {"success": False, "error": f"No open window matching '{query}'."}
    try:
        if w.isMinimized:
            w.restore()
        w.maximize()
        return {"success": True, "title": w.title, "maximized": True}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def close_application(name_or_title: str) -> Dict[str, Any]:
    """Close a matching window gracefully, or terminate matching user processes."""
    q = (name_or_title or "").strip().lower()
    if not q:
        return {"success": False, "error": "Application name cannot be empty."}

    closed_windows = []
    for w in gw.getAllWindows():
        title = (w.title or "").strip()
        if title and q in title.lower():
            try:
                w.close()
                closed_windows.append(title)
            except Exception:
                pass

    if closed_windows:
        time.sleep(0.4)
        return {"success": True, "method": "window_close", "closed": closed_windows}

    # Process fallback for tray/background apps like Spotify
    terminated = []
    protected = {"explorer.exe", "system", "svchost.exe", "csrss.exe", "wininit.exe", "dwm.exe", "lsass.exe"}
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            pname = (proc.info["name"] or "").lower()
            if pname in protected:
                continue
            if q in pname:
                proc.terminate()
                terminated.append(f"{proc.info['name']} ({proc.info['pid']})")
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if terminated:
        return {"success": True, "method": "process_terminate", "closed": terminated}

    return {"success": False, "error": f"No running window or process found matching '{name_or_title}'."}


def inspect_ui_elements(window_query: Optional[str] = None, max_elements: int = 35) -> Dict[str, Any]:
    """Use Windows UI Automation (pywinauto UIA) to detect interactive elements in a window."""
    try:
        from pywinauto import Desktop

        desktop = Desktop(backend="uia")
        target = None
        if window_query:
            q = window_query.lower()
            for win in desktop.windows():
                if q in (win.window_text() or "").lower():
                    target = win
                    break
        else:
            active = get_active_window()
            title = active.get("title", "")
            for win in desktop.windows():
                if (win.window_text() or "") == title:
                    target = win
                    break

        if not target:
            return {"success": False, "error": "Target window not found for UI inspection."}

        elements: List[Dict[str, Any]] = []
        interesting_types = {"Button", "Edit", "MenuItem", "TabItem", "Hyperlink", "CheckBox", "ComboBox"}
        for ctrl in target.descendants():
            ctype = ctrl.element_info.control_type
            name = (ctrl.element_info.name or "").strip()
            if ctype in interesting_types and name:
                rect = ctrl.rectangle()
                elements.append(
                    {
                        "type": ctype,
                        "name": name[:80],
                        "center_x": int((rect.left + rect.right) / 2),
                        "center_y": int((rect.top + rect.bottom) / 2),
                    }
                )
            if len(elements) >= max_elements:
                break

        return {
            "success": True,
            "window": target.window_text(),
            "elements": elements,
        }
    except Exception as exc:
        return {"success": False, "error": f"UI Automation inspection error: {exc}"}
