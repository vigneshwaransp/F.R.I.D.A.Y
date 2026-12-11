"""Native Windows 11 desktop application entrypoint for F.R.I.D.A.Y."""

from __future__ import annotations

import ctypes
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

_INSTANCE_MUTEX = None


def _acquire_single_instance_lock() -> bool:
    """Ensure only one FRIDAY.exe runs at a time; focus existing window if already open."""
    global _INSTANCE_MUTEX
    if _INSTANCE_MUTEX is not None:
        return True
    if sys.platform != "win32":
        return True
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.CreateMutexW(None, False, "Local\\FRIDAY_Desktop_SingleInstance")
        err = ctypes.get_last_error()
        if not handle:
            return True
        if err == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            try:
                user32 = ctypes.windll.user32
                hwnd = user32.FindWindowW(None, "F.R.I.D.A.Y.")
                if hwnd:
                    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                    user32.SetForegroundWindow(hwnd)
            except Exception:
                pass
            return False
        _INSTANCE_MUTEX = handle
    except Exception:
        pass
    return True


# Acquire single-instance lock BEFORE importing heavy FastAPI / uvicorn / webview stacks
if __name__ == "__main__" and not _acquire_single_instance_lock():
    sys.exit(0)

# PyInstaller windowless (`console=False`) apps have sys.stdout/stderr set to None on Windows.
# Redirect before importing uvicorn/pygame/webview so formatters checking .isatty() never fail.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import httpx
import uvicorn

# Ensure `app.*` imports resolve cleanly in both source and PyInstaller modes
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import logger, settings  # noqa: E402
from app.main import app  # noqa: E402


def _find_available_port(preferred: int = 8000) -> int:
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return preferred


def _wait_for_server(url: str, timeout_s: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{url}/api/health", timeout=1.5)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def _launch_app_browser_fallback(url: str) -> None:
    """Fallback to Chromium/Edge standalone app window if WebView2 is unavailable."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge") or "",
        shutil.which("chrome") or "",
    ]
    for exe in candidates:
        if exe and Path(exe).exists():
            proc = subprocess.Popen([exe, f"--app={url}", "--window-size=1220,820"])
            proc.wait()
            return
    import webbrowser

    webbrowser.open(url)
    while True:
        time.sleep(1)


def main() -> None:
    if not _acquire_single_instance_lock():
        return

    port = _find_available_port(settings.FRIDAY_PORT)
    settings.FRIDAY_PORT = port
    app_url = f"http://127.0.0.1:{port}"

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level=settings.FRIDAY_LOG_LEVEL.lower(),
        log_config=None,
        use_colors=False,
    )
    server = uvicorn.Server(config)

    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    if not _wait_for_server(app_url, timeout_s=18.0):
        logger.error("F.R.I.D.A.Y. backend failed to become ready on %s", app_url)
        server.should_exit = True
        return

    logger.info("Launching F.R.I.D.A.Y. Desktop Window at %s", app_url)

    try:
        import webview

        webview.create_window(
            title="F.R.I.D.A.Y.",
            url=app_url,
            width=1220,
            height=820,
            min_size=(900, 620),
            background_color="#000000",
            text_select=True,
        )
        webview.start(gui="edgechromium")
    except Exception as exc:
        logger.warning("Native WebView2 window fallback (%s); using app-mode window.", exc)
        _launch_app_browser_fallback(app_url)
    finally:
        server.should_exit = True
        server_thread.join(timeout=3.0)


if __name__ == "__main__":
    main()
