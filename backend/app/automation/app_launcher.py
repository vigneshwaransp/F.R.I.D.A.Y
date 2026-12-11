"""Dynamic Windows 11 application discovery, launching, project resolution, and dev-server runner."""

from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
import shutil
import subprocess
import time
import winreg
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import psutil

from app.config import logger
from app.security.command_validator import validate_safe_app_name

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

# Dynamic in-memory cache for discovered Windows applications
_APP_CACHE: Dict[str, str] = {}
_APP_CACHE_TS: float = 0.0
_RUNNING_DEV_SERVERS: Dict[str, Dict[str, Any]] = {}

_IGNORED_EXE_SUBSTRINGS = (
    "unins",
    "uninstall",
    "setup",
    "redist",
    "vcredist",
    "dxsetup",
    "crash",
    "reporter",
    "updater",
    "update",
    "elevate",
    "helper",
    "installer",
    "battleye",
    "easyanticheat",
    "cleanup",
)

_FILLER_PHRASES = (
    "in my computer",
    "on my computer",
    "in my laptop",
    "on my laptop",
    "on my pc",
    "in my pc",
    "for desktop",
    "desktop app",
    "application",
    "software",
    "program",
    "browser",
    "game",
    "app",
)


def _is_main_exe(exe_path: Path) -> bool:
    stem = exe_path.stem.lower()
    if not exe_path.is_file() or exe_path.suffix.lower() != ".exe":
        return False
    return not any(bad in stem for bad in _IGNORED_EXE_SUBSTRINGS)


def _normalize_app_query(raw: str) -> str:
    """Strip conversational filler like 'game', 'for desktop', 'in my laptop'."""
    text = re.sub(r"[®™©]+", " ", (raw or "").strip().lower())
    text = re.sub(r"^\s*(?:the|my|a)\s+", "", text)
    changed = True
    while changed:
        changed = False
        for phrase in _FILLER_PHRASES:
            pattern = rf"(?:^|\s){re.escape(phrase)}$"
            new_text = re.sub(pattern, "", text).strip()
            if new_text != text:
                text = new_text
                changed = True
    return re.sub(r"\s+", " ", text).strip()


def _clean_key_name(name: str) -> str:
    cleaned = re.sub(r"[®™©]+", "", (name or "").strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_exe_path(raw: str) -> Optional[str]:
    """Strip quotes and arguments from registry command/icon strings."""
    if not raw:
        return None
    val = os.path.expandvars(raw.strip())
    if val.startswith('"') and '"' in val[1:]:
        candidate = val[1 : val.index('"', 1)]
    else:
        candidate = val.split(",")[0].split(" /")[0].split(" -")[0].strip()
    if candidate and Path(candidate).exists():
        return candidate
    return None


def _scan_registry_app_paths() -> Dict[str, str]:
    """Discover installed apps from Windows Registry App Paths & Uninstall entries."""
    found: Dict[str, str] = {}
    app_paths_subkeys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths"),
    ]
    for hive, subkey in app_paths_subkeys:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                count = winreg.QueryInfoKey(key)[0]
                for i in range(count):
                    try:
                        name = winreg.EnumKey(key, i)
                        with winreg.OpenKey(key, name) as sk:
                            exe_val, _ = winreg.QueryValueEx(sk, "")
                            cleaned = _clean_exe_path(str(exe_val))
                            if cleaned:
                                stem = Path(name).stem.lower()
                                found.setdefault(stem, cleaned)
                    except OSError:
                        continue
        except OSError:
            continue

    uninstall_subkeys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, subkey in uninstall_subkeys:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                count = winreg.QueryInfoKey(key)[0]
                for i in range(count):
                    try:
                        sub = winreg.EnumKey(key, i)
                        with winreg.OpenKey(key, sub) as sk:
                            dname, _ = winreg.QueryValueEx(sk, "DisplayName")
                            app_key = _clean_key_name(str(dname))
                            if not app_key:
                                continue
                            picked: Optional[str] = None
                            try:
                                icon, _ = winreg.QueryValueEx(sk, "DisplayIcon")
                                cleaned = _clean_exe_path(str(icon))
                                if cleaned and cleaned.lower().endswith(".exe") and _is_main_exe(Path(cleaned)):
                                    picked = cleaned
                            except OSError:
                                pass
                            if not picked:
                                try:
                                    inst_loc, _ = winreg.QueryValueEx(sk, "InstallLocation")
                                    inst_dir = Path(os.path.expandvars(str(inst_loc).strip().strip('"')))
                                    if inst_dir.is_dir():
                                        exes = [p for p in inst_dir.glob("*.exe") if _is_main_exe(p)]
                                        if exes:
                                            exes.sort(
                                                key=lambda p: (
                                                    app_key in p.stem.lower() or p.stem.lower() in app_key,
                                                    p.stat().st_size,
                                                ),
                                                reverse=True,
                                            )
                                            picked = str(exes[0])
                                except OSError:
                                    pass
                            if picked:
                                found.setdefault(app_key, picked)
                    except OSError:
                        continue
        except OSError:
            continue
    return found


def _scan_start_menu_and_desktop_apps() -> Dict[str, str]:
    """Index Start Menu and Desktop .lnk and .url shortcuts dynamically."""
    found: Dict[str, str] = {}
    roots = [
        Path(os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs")),
        Path(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"),
        Path.home() / "Desktop",
        Path(os.path.expandvars(r"%USERPROFILE%\OneDrive\Desktop")),
        Path(os.path.expandvars(r"%PUBLIC%\Desktop")),
    ]
    seen_roots: set[Path] = set()
    for root in roots:
        if root in seen_roots or not root.exists():
            continue
        seen_roots.add(root)
        for pattern in ("*.lnk", "*.url"):
            try:
                for shortcut in root.rglob(pattern):
                    name = _clean_key_name(shortcut.stem)
                    if not name or "uninstall" in name:
                        continue
                    found.setdefault(name, str(shortcut))
            except OSError:
                continue
    return found


def _scan_steam_games() -> Dict[str, str]:
    """Dynamically discover installed Steam games from Steam library folders & ACF manifests."""
    found: Dict[str, str] = {}
    steam_roots: List[Path] = []
    for hive, subkey, valname in [
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
    ]:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                val, _ = winreg.QueryValueEx(key, valname)
                p = Path(str(val))
                if p.exists():
                    steam_roots.append(p)
        except OSError:
            continue

    library_dirs: List[Path] = []
    for sr in steam_roots:
        sa = sr / "steamapps"
        if sa.is_dir():
            library_dirs.append(sa)
        vdf = sa / "libraryfolders.vdf"
        if vdf.is_file():
            try:
                raw = vdf.read_text(encoding="utf-8", errors="ignore")
                for m in re.findall(r'"path"\s+"([^"]+)"', raw):
                    lib = Path(m.replace("\\\\", "\\")) / "steamapps"
                    if lib.is_dir() and lib not in library_dirs:
                        library_dirs.append(lib)
            except OSError:
                pass

    for lib in library_dirs:
        for acf in lib.glob("appmanifest_*.acf"):
            try:
                raw = acf.read_text(encoding="utf-8", errors="ignore")
                appid_m = re.search(r'"appid"\s+"(\d+)"', raw)
                name_m = re.search(r'"name"\s+"([^"]+)"', raw)
                if appid_m and name_m:
                    gname = _clean_key_name(name_m.group(1))
                    if gname and "steamworks" not in gname and "proton" not in gname:
                        found.setdefault(gname, f"steam://rungameid/{appid_m.group(1)}")
            except OSError:
                continue
    return found


def _scan_epic_games() -> Dict[str, str]:
    """Dynamically discover installed Epic Games titles via Epic manifests."""
    found: Dict[str, str] = {}
    manifest_dir = Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
    if not manifest_dir.is_dir():
        return found
    for item in manifest_dir.glob("*.item"):
        try:
            data = json.loads(item.read_text(encoding="utf-8", errors="ignore"))
            dname = _clean_key_name(str(data.get("DisplayName") or ""))
            if not dname:
                continue
            inst = Path(str(data.get("InstallLocation") or ""))
            launch_exe = str(data.get("LaunchExecutable") or "")
            if inst.is_dir() and launch_exe and (inst / launch_exe).is_file():
                found.setdefault(dname, str(inst / launch_exe))
                continue
            ns = data.get("CatalogNamespace")
            cid = data.get("CatalogItemId")
            app_name = data.get("AppName")
            if ns and cid and app_name:
                found.setdefault(dname, f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app_name}?action=launch&silent=true")
        except Exception:
            continue
    return found


def _scan_drive_app_dirs() -> Dict[str, str]:
    """Shallow-scan common per-drive app/game directories (XboxGames, Games, Programs, Program Files)."""
    found: Dict[str, str] = {}
    candidate_roots: List[Path] = [
        Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs")),
        Path(r"C:\Program Files"),
        Path(r"C:\Program Files (x86)"),
    ]
    try:
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in (part.opts or "").lower():
                continue
            mp = Path(part.mountpoint)
            for folder_name in ("XboxGames", "Games", "Programs"):
                sub = mp / folder_name
                if sub.is_dir():
                    candidate_roots.append(sub)
    except Exception:
        pass

    seen: set[Path] = set()
    for root in candidate_roots:
        if root in seen or not root.is_dir():
            continue
        seen.add(root)
        try:
            for app_dir in root.iterdir():
                if not app_dir.is_dir():
                    continue
                dname = _clean_key_name(app_dir.name)
                if not dname:
                    continue
                search_dirs = [app_dir, app_dir / "Content", app_dir / "bin", app_dir / "Binaries" / "Win64"]
                exes: List[Path] = []
                for sd in search_dirs:
                    if sd.is_dir():
                        try:
                            exes.extend(p for p in sd.glob("*.exe") if _is_main_exe(p))
                        except OSError:
                            continue
                if exes:
                    exes.sort(
                        key=lambda p: (
                            "gamelaunchhelper" in p.stem.lower(),
                            dname.split()[0] in p.stem.lower(),
                            p.stat().st_size,
                        ),
                        reverse=True,
                    )
                    found.setdefault(dname, str(exes[0]))
        except OSError:
            continue
    return found


def _scan_uwp_start_apps() -> Dict[str, str]:
    """Discover Microsoft Store / UWP apps via PowerShell Get-StartApps."""
    found: Dict[str, str] = {}
    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            creationflags=_NO_WINDOW,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            items = json.loads(proc.stdout)
            if isinstance(items, dict):
                items = [items]
            for item in items:
                name = _clean_key_name(item.get("Name") or "")
                app_id = (item.get("AppID") or "").strip()
                if name and app_id:
                    found.setdefault(name, f"shell:AppsFolder\\{app_id}")
    except Exception:
        pass
    return found


def get_discovered_apps(force_refresh: bool = False) -> Dict[str, str]:
    """Build or return cached map of all installed Windows applications and games."""
    global _APP_CACHE, _APP_CACHE_TS
    if not force_refresh and _APP_CACHE and (time.monotonic() - _APP_CACHE_TS) < 300.0:
        return _APP_CACHE

    combined: Dict[str, str] = {}
    combined.update(_scan_start_menu_and_desktop_apps())
    combined.update(_scan_registry_app_paths())
    combined.update(_scan_steam_games())
    combined.update(_scan_epic_games())
    combined.update(_scan_drive_app_dirs())
    combined.update(_scan_uwp_start_apps())

    # Common concise natural aliases mapped dynamically onto discovered targets
    natural_synonyms = {
        "vs code": ["visual studio code", "code"],
        "vscode": ["visual studio code", "code"],
        "chrome": ["google chrome", "chrome"],
        "edge": ["microsoft edge", "msedge"],
        "file explorer": ["explorer", "windows explorer"],
        "explorer": ["explorer.exe"],
        "terminal": ["windows terminal", "wt", "powershell"],
        "settings": ["ms-settings:"],
        "notepad": ["notepad"],
        "calculator": ["calculator", "calc"],
        "paint": ["paint", "mspaint"],
        "task manager": ["task manager", "taskmgr"],
    }
    for alias, candidates in natural_synonyms.items():
        if alias in combined:
            continue
        for c in candidates:
            if c.endswith(":"):
                combined[alias] = c
                break
            if c in combined:
                combined[alias] = combined[c]
                break
            on_path = shutil.which(c)
            if on_path:
                combined[alias] = on_path
                break

    _APP_CACHE = combined
    _APP_CACHE_TS = time.monotonic()
    return _APP_CACHE


def find_installed_apps(query: str = "", limit: int = 40) -> List[Dict[str, str]]:
    """Find installed Windows apps dynamically matching an optional query."""
    q = _normalize_app_query(query) or (query or "").strip().lower()
    apps = get_discovered_apps()
    results: List[Dict[str, str]] = []
    q_tokens = set(re.findall(r"[a-z0-9]+", q))
    scored: List[Tuple[int, str, str]] = []
    for name, target in apps.items():
        if not q:
            scored.append((0, name, target))
            continue
        if q in name:
            scored.append((100 - min(len(name), 90), name, target))
            continue
        name_tokens = set(re.findall(r"[a-z0-9]+", name))
        if q_tokens and q_tokens.issubset(name_tokens):
            scored.append((80 - min(len(name), 70), name, target))
    scored.sort(key=lambda x: (-x[0], x[1]))
    for _, name, target in scored[:limit]:
        results.append({"name": name, "target": target})
    return results


def _resolve_app_target(app_name: str) -> Optional[str]:
    raw_key = _clean_key_name(app_name)
    norm_key = _normalize_app_query(app_name)
    candidates_to_try = [k for k in (raw_key, norm_key) if k]
    if not candidates_to_try:
        return None

    # Direct explicit file path or URI scheme
    if raw_key.endswith(":") or (Path(app_name).exists() and Path(app_name).is_file()):
        return app_name

    # Check installed Windows GUI applications, Start Menu, UWP/Store apps & games BEFORE CLI PATH
    apps = get_discovered_apps()
    for cand in candidates_to_try:
        if cand in apps:
            return apps[cand]

    # Token-overlap / substring matching across discovered apps
    for cand in candidates_to_try:
        substring_hits = [name for name in apps if cand in name]
        if substring_hits:
            substring_hits.sort(key=lambda n: (n.startswith(cand), -len(n)), reverse=True)
            return apps[substring_hits[0]]

        cand_tokens = set(re.findall(r"[a-z0-9]+", cand))
        if cand_tokens:
            token_hits: List[Tuple[int, int, str]] = []
            for name in apps:
                nt = set(re.findall(r"[a-z0-9]+", name))
                if cand_tokens.issubset(nt):
                    token_hits.append((len(nt), len(name), name))
            if token_hits:
                token_hits.sort()
                return apps[token_hits[0][2]]

    # Fallback to executables on Windows PATH (e.g. notepad, calc, cmd, wt)
    for cand in candidates_to_try:
        direct = shutil.which(cand) or shutil.which(f"{cand}.exe")
        if direct:
            return direct

    # Fuzzy match across all discovered Windows apps
    all_keys = list(apps.keys())
    for cand in candidates_to_try:
        close = difflib.get_close_matches(cand, all_keys, n=1, cutoff=0.62)
        if close:
            return apps[close[0]]

    return None


def open_application(app_name: str, args: Optional[List[str]] = None) -> Dict[str, Any]:
    """Dynamically locate and launch any installed Windows 11 application."""
    check = validate_safe_app_name(app_name)
    if not check.allowed:
        return {"success": False, "error": check.reason}

    target = _resolve_app_target(app_name)
    if not target:
        get_discovered_apps(force_refresh=True)
        target = _resolve_app_target(app_name)

    if not target:
        return {
            "success": False,
            "error": f"Could not locate installed application matching '{app_name}'.",
        }

    try:
        t_low = target.lower()
        if (
            t_low.startswith(("shell:", "ms-settings:", "steam://", "com.epicgames.launcher://", "http://", "https://"))
            or t_low.endswith((".lnk", ".url"))
        ):
            os.startfile(target)  # type: ignore[attr-defined]
            return {"success": True, "app": app_name, "target": target, "method": "os.startfile"}

        cmd = [target] + (args or [])
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
            close_fds=True,
        )
        return {
            "success": True,
            "app": app_name,
            "target": target,
            "pid": proc.pid,
            "method": "subprocess",
        }
    except Exception as exc:
        logger.error("Failed launching %s (%s): %s", app_name, target, exc)
        return {"success": False, "app": app_name, "error": str(exc)}


def open_file_default(path: str) -> Dict[str, Any]:
    """Open any file with its default Windows application."""
    p = Path(path).expanduser()
    if not p.exists():
        return {"success": False, "error": f"File does not exist: {p}"}
    try:
        os.startfile(str(p))  # type: ignore[attr-defined]
        return {"success": True, "path": str(p)}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def open_directory(path: str) -> Dict[str, Any]:
    """Open any directory in Windows File Explorer."""
    expanded = path.strip()
    aliases = {
        "downloads": str(Path.home() / "Downloads"),
        "desktop": str(Path.home() / "Desktop"),
        "documents": str(Path.home() / "Documents"),
        "pictures": str(Path.home() / "Pictures"),
        "home": str(Path.home()),
    }
    resolved_str = aliases.get(expanded.lower(), expanded)
    p = Path(resolved_str).expanduser()
    if not p.exists() or not p.is_dir():
        return {"success": False, "error": f"Directory not found: {p}"}
    try:
        subprocess.Popen(["explorer.exe", str(p)])
        return {"success": True, "path": str(p)}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def _get_search_roots() -> List[Path]:
    """Dynamically enumerate user folders and all fixed Windows drive roots."""
    roots: List[Path] = [
        Path.home() / "Projects",
        Path.home() / "Desktop",
        Path.home() / "Documents",
        Path.home(),
    ]
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts.lower():
            continue
        p = Path(part.mountpoint)
        if p.exists() and p not in roots:
            roots.append(p)
    return roots


def _matches_project_name(directory: Path, query: str) -> bool:
    if directory.name.lower() == query:
        return True
    pkg = directory / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore"))
            if str(data.get("name", "")).lower() == query:
                return True
        except Exception:
            pass
    pyproject = directory / "pyproject.toml"
    if pyproject.exists():
        try:
            if f'name = "{query}"' in pyproject.read_text(encoding="utf-8", errors="ignore").lower():
                return True
        except Exception:
            pass
    return False


def resolve_project_directory(project_name_or_path: str) -> Optional[Path]:
    """Dynamically locate a developer project directory across all fixed Windows drives."""
    candidate = Path(project_name_or_path).expanduser()
    if candidate.exists() and candidate.is_dir():
        return candidate.resolve()

    query = project_name_or_path.strip().lower()
    if not query:
        return None

    skip = {"windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "node_modules", ".git"}
    for root in _get_search_roots():
        if not root.exists():
            continue
        if _matches_project_name(root, query):
            return root
        try:
            for child in root.iterdir():
                if not child.is_dir() or child.name.lower() in skip:
                    continue
                if _matches_project_name(child, query):
                    return child
                # Check 1 level deeper for workspace folders (e.g. D:\Projects\MyApp)
                try:
                    for sub in child.iterdir():
                        if sub.is_dir() and sub.name.lower() not in skip and _matches_project_name(sub, query):
                            return sub
                except (PermissionError, OSError):
                    continue
        except (PermissionError, OSError):
            continue
    return None


def open_vscode_project(project_name_or_path: str) -> Dict[str, Any]:
    """Open a dynamically resolved project folder in Visual Studio Code."""
    proj = resolve_project_directory(project_name_or_path)
    if not proj:
        return {"success": False, "error": f"Could not find project directory '{project_name_or_path}'."}

    code_target = _resolve_app_target("vs code") or _resolve_app_target("visual studio code") or shutil.which("code")
    if not code_target:
        return {"success": False, "error": "Visual Studio Code executable not found."}
    try:
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        if code_target.lower().endswith(".cmd"):
            subprocess.Popen(
                ["cmd", "/c", code_target, str(proj)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags | _NO_WINDOW,
                close_fds=True,
            )
        else:
            subprocess.Popen(
                [code_target, str(proj)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
                close_fds=True,
            )
        time.sleep(1.0)
        try:
            from app.automation.windows_control import focus_window

            focus_window("Visual Studio Code")
        except Exception:
            pass
        return {"success": True, "project_path": str(proj), "editor": code_target}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def start_dev_server(project_name_or_path: str, command: Optional[str] = None) -> Dict[str, Any]:
    """Start a project's development server and monitor initial output."""
    proj = resolve_project_directory(project_name_or_path)
    if not proj:
        return {"success": False, "error": f"Project not found: {project_name_or_path}"}

    chosen_cmd = (command or "").strip()
    if not chosen_cmd:
        if (proj / "package.json").exists():
            chosen_cmd = "npm run dev"
        elif (proj / "backend" / "app" / "main.py").exists():
            chosen_cmd = "uvicorn app.main:app --reload"
        elif (proj / "manage.py").exists():
            chosen_cmd = "python manage.py runserver"
        else:
            return {"success": False, "error": f"Could not infer dev server command in {proj}"}

    allowed_dev_cmds = (
        "npm run dev",
        "npm start",
        "yarn dev",
        "pnpm dev",
        "vite",
        "uvicorn ",
        "python -m uvicorn",
        "python manage.py runserver",
    )
    if not any(chosen_cmd.lower().startswith(p) for p in allowed_dev_cmds):
        return {
            "success": False,
            "error": f"Dev command '{chosen_cmd}' is outside the safe dev-server allowlist.",
        }

    try:
        proc = subprocess.Popen(
            chosen_cmd,
            cwd=str(proj),
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            creationflags=_NO_WINDOW,
        )

        def _read_initial() -> List[str]:
            lines: List[str] = []
            if not proc.stdout:
                return lines
            for _ in range(12):
                line = proc.stdout.readline()
                if not line:
                    break
                lines.append(line.rstrip())
                if "ready" in line.lower() or "localhost:" in line.lower() or "running on" in line.lower():
                    break
            return lines

        logs: List[str] = []
        try:
            logs = await asyncio.wait_for(asyncio.to_thread(_read_initial), timeout=4.0)
        except asyncio.TimeoutError:
            pass

        running = proc.poll() is None
        _RUNNING_DEV_SERVERS[str(proj)] = {
            "pid": proc.pid,
            "command": chosen_cmd,
            "cwd": str(proj),
            "process": proc,
            "started_at": time.time(),
        }
        return {
            "success": running,
            "pid": proc.pid,
            "project": str(proj),
            "command": chosen_cmd,
            "running": running,
            "initial_output": "\n".join(logs[-10:]),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}
