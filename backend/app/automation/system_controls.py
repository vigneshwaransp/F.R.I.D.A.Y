"""Full Windows 11 system-level controls: audio, media, brightness, clipboard, power, and processes."""

from __future__ import annotations

import ctypes
import subprocess
from typing import Any, Dict, List

import psutil

from app.security.command_validator import validate_powershell_command
from app.security.permissions import permission_manager

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

# Windows Virtual-Key codes for system media & volume keys
_VK_VOLUME_MUTE = 0xAD
_VK_VOLUME_DOWN = 0xAE
_VK_VOLUME_UP = 0xAF
_VK_MEDIA_NEXT_TRACK = 0xB0
_VK_MEDIA_PREV_TRACK = 0xB1
_VK_MEDIA_STOP = 0xB2
_VK_MEDIA_PLAY_PAUSE = 0xB3
_KEYEVENTF_KEYUP = 0x0002


def _tap_vk(vk_code: int, times: int = 1) -> None:
    user32 = ctypes.windll.user32
    for _ in range(max(1, min(50, times))):
        user32.keybd_event(vk_code, 0, 0, 0)
        user32.keybd_event(vk_code, 0, _KEYEVENTF_KEYUP, 0)


def control_system_audio(action: str, level: int | None = None) -> Dict[str, Any]:
    """Control Windows master speaker volume or media playback."""
    act = (action or "").strip().lower()
    if act == "mute":
        _tap_vk(_VK_VOLUME_MUTE, 1)
        return {"success": True, "action": "mute_toggled"}
    if act == "volume_up":
        steps = max(1, min(25, (level or 10) // 2))
        _tap_vk(_VK_VOLUME_UP, steps)
        return {"success": True, "action": "volume_up", "steps": steps}
    if act == "volume_down":
        steps = max(1, min(25, (level or 10) // 2))
        _tap_vk(_VK_VOLUME_DOWN, steps)
        return {"success": True, "action": "volume_down", "steps": steps}
    if act == "set_volume" and level is not None:
        target = max(0, min(100, int(level)))
        # Reset to 0 via 50 down taps then raise to target/2 steps (each Windows step = 2%)
        _tap_vk(_VK_VOLUME_DOWN, 50)
        if target > 0:
            _tap_vk(_VK_VOLUME_UP, max(1, round(target / 2)))
        return {"success": True, "action": "set_volume", "percent": target}
    if act in ("play_pause", "play", "pause"):
        _tap_vk(_VK_MEDIA_PLAY_PAUSE, 1)
        return {"success": True, "action": "media_play_pause"}
    if act in ("next", "next_track"):
        _tap_vk(_VK_MEDIA_NEXT_TRACK, 1)
        return {"success": True, "action": "media_next_track"}
    if act in ("previous", "prev", "prev_track"):
        _tap_vk(_VK_MEDIA_PREV_TRACK, 1)
        return {"success": True, "action": "media_prev_track"}
    if act == "stop_media":
        _tap_vk(_VK_MEDIA_STOP, 1)
        return {"success": True, "action": "media_stop"}
    return {"success": False, "error": f"Unsupported audio/media action: {action}"}


def set_screen_brightness(percent: int) -> Dict[str, Any]:
    """Adjust Windows laptop display brightness via WMI (0-100%)."""
    lvl = max(0, min(100, int(percent)))
    try:
        ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {lvl})"
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            timeout=6,
            creationflags=_NO_WINDOW,
        )
        if proc.returncode == 0:
            return {"success": True, "brightness_percent": lvl}
        return {"success": False, "error": (proc.stderr or "Brightness WMI not supported on external monitor").strip()}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def get_clipboard() -> Dict[str, Any]:
    """Read current Windows clipboard text."""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=_NO_WINDOW,
        )
        return {"success": proc.returncode == 0, "text": (proc.stdout or "")[:8000]}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def set_clipboard(text: str) -> Dict[str, Any]:
    """Write text to Windows clipboard."""
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
            input=text or "",
            text=True,
            check=True,
            timeout=4,
            creationflags=_NO_WINDOW,
        )
        return {"success": True, "length": len(text or "")}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def list_processes(query: str = "", limit: int = 25) -> Dict[str, Any]:
    """List live Windows processes dynamically."""
    q = (query or "").strip().lower()
    procs: List[Dict[str, Any]] = []
    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
        try:
            name = p.info["name"] or ""
            if q and q not in name.lower():
                continue
            mem_mb = round((p.info["memory_info"].rss / (1024 * 1024)), 1) if p.info.get("memory_info") else 0.0
            procs.append(
                {
                    "pid": p.info["pid"],
                    "name": name,
                    "cpu_percent": round(p.info.get("cpu_percent") or 0.0, 1),
                    "memory_mb": mem_mb,
                }
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    procs.sort(key=lambda x: x["memory_mb"], reverse=True)
    return {"success": True, "count": len(procs), "processes": procs[:limit]}


async def system_power_action(action: str) -> Dict[str, Any]:
    """Lock, sleep, restart, or shutdown Windows (destructive actions require explicit approval)."""
    act = (action or "").strip().lower()
    if act == "lock":
        ctypes.windll.user32.LockWorkStation()
        return {"success": True, "action": "locked_workstation"}

    if act not in ("sleep", "restart", "shutdown"):
        return {"success": False, "error": f"Unknown power action: {action}"}

    approved = await permission_manager.request_approval(
        approval_type="admin_action",
        title=f"Confirm Windows {act.title()}",
        summary=f"Execute Windows system power action: {act.upper()}?",
        details={"action": act},
    )
    if not approved:
        return {"success": False, "error": f"Power action '{act}' cancelled by user."}

    if act == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=_NO_WINDOW)
    elif act == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "3"], creationflags=_NO_WINDOW)
    elif act == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "3"], creationflags=_NO_WINDOW)
    return {"success": True, "action": act}


async def run_system_powershell(command: str) -> Dict[str, Any]:
    """
    Execute a PowerShell system command:
    - Read-only allowlisted cmdlets run immediately.
    - Non-allowlisted safe commands require explicit user approval (destructive OS wipe patterns remain blocked).
    """
    cmd = (command or "").strip()
    check = validate_powershell_command(cmd)
    if check.allowed:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=12,
            creationflags=_NO_WINDOW,
        )
        return {
            "success": proc.returncode == 0,
            "stdout": (proc.stdout or "")[:6000],
            "stderr": (proc.stderr or "")[:1500],
        }

    # Block permanently dangerous patterns unconditionally
    if "Blocked dangerous PowerShell pattern" in check.reason:
        return {"success": False, "blocked": True, "error": check.reason}

    # Otherwise gate general PowerShell system administration behind explicit user approval
    approved = await permission_manager.request_approval(
        approval_type="restricted_powershell",
        title="Approve System PowerShell Command",
        summary=f"Run PowerShell command on your Windows 11 system?\n\n{cmd}",
        details={"command": cmd},
    )
    if not approved:
        return {"success": False, "error": "PowerShell command rejected by user."}

    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        capture_output=True,
        text=True,
        timeout=20,
        creationflags=_NO_WINDOW,
    )
    return {
        "success": proc.returncode == 0,
        "stdout": (proc.stdout or "")[:6000],
        "stderr": (proc.stderr or "")[:1500],
    }
