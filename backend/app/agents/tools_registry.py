"""Specialized Agent wrappers & Groq tool definitions for Desktop, Browser, File, System, Memory, and Voice."""

from __future__ import annotations

from typing import Any, Dict, List

from app.agents.communication_agent import open_communication_platform, prepare_and_confirm_message
from app.agents.memory_agent import memory_agent
from app.automation import (
    app_launcher,
    browser_control,
    file_manager,
    keyboard_control,
    mouse_control,
    screenshot,
    system_controls,
    windows_control,
)
from app.monitoring.system_monitor import get_system_snapshot
from app.security.command_validator import validate_powershell_command


# Compact tool definitions exposed to Groq function calling (optimized for low TPM)
FRIDAY_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Launch a Windows app (chrome, vs code, notepad, spotify, calculator, explorer, terminal).",
            "parameters": {
                "type": "object",
                "properties": {"app_name": {"type": "string"}},
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_vscode_project",
            "description": "Open a project folder (e.g. 'Veronica') in VS Code.",
            "parameters": {
                "type": "object",
                "properties": {"project": {"type": "string"}},
                "required": ["project"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "start_dev_server",
            "description": "Start a project's dev server and check startup logs.",
            "parameters": {
                "type": "object",
                "properties": {"project": {"type": "string"}, "command": {"type": "string"}},
                "required": ["project"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "manage_window",
            "description": "Focus, minimize, maximize, close, or list Windows windows.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["focus", "minimize", "maximize", "close", "list", "active"]},
                    "target": {"type": "string"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_directory",
            "description": "Open a folder in File Explorer (Downloads, Desktop, Documents, or path).",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "type_text",
            "description": "Type text into the focused window.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "press_enter": {"type": "boolean"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "press_hotkey",
            "description": "Press a keyboard shortcut e.g. ['ctrl','shift','s'].",
            "parameters": {
                "type": "object",
                "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
                "required": ["keys"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mouse_action",
            "description": "Mouse click, double_click, right_click, move, scroll, or inspect_ui.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["click", "double_click", "right_click", "move", "scroll", "inspect_ui"]},
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "direction": {"type": "string", "enum": ["up", "down"]},
                    "amount": {"type": "integer"},
                    "window_query": {"type": "string"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_screen",
            "description": "Capture desktop screenshot and analyze what is displayed via vision.",
            "parameters": {
                "type": "object",
                "properties": {"question": {"type": "string"}},
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "take_screenshot",
            "description": "Capture and save a desktop screenshot.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "file_operation",
            "description": "Manage files/folders/PDFs (create_folder, search_files, read_document, open_file, rename_file, move_file, copy_file, delete_file, organize_folder, find_duplicates).",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "create_folder",
                            "search_files",
                            "read_document",
                            "open_file",
                            "rename_file",
                            "move_file",
                            "copy_file",
                            "delete_file",
                            "organize_folder",
                            "find_duplicates",
                        ],
                    },
                    "path": {"type": "string"},
                    "destination": {"type": "string"},
                    "query": {"type": "string"},
                    "extension": {"type": "string"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_action",
            "description": "Playwright browser automation: navigate, search_google, play_youtube, play_spotify, click_text, extract_links, extract_text, click, fill, screenshot, download.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "navigate",
                            "search_google",
                            "play_youtube",
                            "play_spotify",
                            "click_text",
                            "extract_links",
                            "extract_text",
                            "click",
                            "fill",
                            "screenshot",
                            "download",
                        ],
                    },
                    "url": {"type": "string"},
                    "query": {"type": "string"},
                    "selector": {"type": "string"},
                    "text": {"type": "string"},
                    "new_tab": {"type": "boolean"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "communication_action",
            "description": "Open WhatsApp/Gmail/Telegram or draft a message/email (requires explicit approval).",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["open_platform", "draft_message"]},
                    "platform": {"type": "string", "enum": ["whatsapp", "gmail", "telegram"]},
                    "recipient": {"type": "string"},
                    "subject": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["action", "platform"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_metrics",
            "description": "Get laptop CPU, RAM, NVIDIA GPU, temp, VRAM, battery, disk, network, processes.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "memory_operation",
            "description": "Save or search approved persistent SQLite user memory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["save", "search"]},
                    "category": {"type": "string", "enum": ["preference", "project", "app", "shortcut", "fact", "task_summary"]},
                    "key": {"type": "string"},
                    "value": {"type": "string"},
                    "query": {"type": "string"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "system_control",
            "description": "Control Windows system: volume_up, volume_down, set_volume, mute, play_pause, next_track, prev_track, set_brightness, get_clipboard, set_clipboard, list_processes, find_apps, lock, sleep, restart, shutdown.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "volume_up",
                            "volume_down",
                            "set_volume",
                            "mute",
                            "play_pause",
                            "next_track",
                            "prev_track",
                            "set_brightness",
                            "get_clipboard",
                            "set_clipboard",
                            "list_processes",
                            "find_apps",
                            "lock",
                            "sleep",
                            "restart",
                            "shutdown",
                        ],
                    },
                    "value": {"type": "integer", "description": "Volume or brightness 0-100."},
                    "text": {"type": "string", "description": "Clipboard text or app/process filter query."},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "safe_powershell_inspect",
            "description": "Run Windows PowerShell command (read-only cmdlets auto-run; system changes require explicit approval).",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
]


async def execute_tool_call(tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch a validated tool call to the appropriate domain agent."""
    if tool_name == "open_application":
        return app_launcher.open_application(args.get("app_name", ""))

    if tool_name == "open_vscode_project":
        return app_launcher.open_vscode_project(args.get("project", ""))

    if tool_name == "start_dev_server":
        return await app_launcher.start_dev_server(args.get("project", ""), args.get("command"))

    if tool_name == "manage_window":
        act = args.get("action", "list")
        target = args.get("target", "")
        if act == "list":
            return {"success": True, "windows": windows_control.list_open_windows()}
        if act == "active":
            return windows_control.get_active_window()
        if act == "focus":
            return windows_control.focus_window(target)
        if act == "minimize":
            return windows_control.minimize_window(target)
        if act == "maximize":
            return windows_control.maximize_window(target)
        if act == "close":
            return windows_control.close_application(target)
        return {"success": False, "error": f"Unknown window action: {act}"}

    if tool_name == "open_directory":
        return app_launcher.open_directory(args.get("path", ""))

    if tool_name == "type_text":
        return keyboard_control.type_text(
            args.get("text", ""),
            press_enter=bool(args.get("press_enter", False)),
        )

    if tool_name == "press_hotkey":
        return keyboard_control.press_hotkey(args.get("keys", []))

    if tool_name == "mouse_action":
        act = args.get("action", "click")
        if act == "move":
            return mouse_control.move_mouse(args.get("x", 0), args.get("y", 0))
        if act == "click":
            return mouse_control.click_mouse(args.get("x"), args.get("y"), button="left", clicks=1)
        if act == "double_click":
            return mouse_control.click_mouse(args.get("x"), args.get("y"), button="left", clicks=2)
        if act == "right_click":
            return mouse_control.click_mouse(args.get("x"), args.get("y"), button="right", clicks=1)
        if act == "scroll":
            return mouse_control.scroll_mouse(args.get("amount", 400), args.get("direction", "down"))
        if act == "inspect_ui":
            return windows_control.inspect_ui_elements(args.get("window_query"))
        return {"success": False, "error": f"Unknown mouse action: {act}"}

    if tool_name == "analyze_screen":
        return await screenshot.analyze_screen(args.get("question", "Describe what is on screen."))

    if tool_name == "take_screenshot":
        return screenshot.capture_screenshot()

    if tool_name == "file_operation":
        act = args.get("action", "")
        path = args.get("path", "")
        dst = args.get("destination", "")
        if act == "create_folder":
            return file_manager.create_folder(path)
        if act == "search_files":
            return file_manager.search_files(
                query=args.get("query", ""),
                root_dir=path or None,
                extension=args.get("extension"),
            )
        if act == "read_document":
            return file_manager.read_document(path)
        if act == "open_file":
            return app_launcher.open_file_default(str(file_manager.resolve_user_path(path)))
        if act == "rename_file":
            return await file_manager.rename_file(path, dst)
        if act == "move_file":
            return await file_manager.move_file(path, dst)
        if act == "copy_file":
            return await file_manager.copy_file(path, dst)
        if act == "delete_file":
            return await file_manager.delete_file(path)
        if act == "organize_folder":
            return file_manager.organize_folder(path or "Downloads", args.get("extension"))
        if act == "find_duplicates":
            return file_manager.find_duplicate_files(path or "Downloads")
        return {"success": False, "error": f"Unknown file action: {act}"}

    if tool_name == "browser_action":
        act = args.get("action", "")
        if act == "navigate":
            return await browser_control.browser_controller.navigate(
                args.get("url", ""),
                new_tab=bool(args.get("new_tab", False)),
            )
        if act == "search_google":
            return await browser_control.browser_controller.search_google(
                args.get("query", ""),
                new_tab=bool(args.get("new_tab", False)),
            )
        if act == "play_youtube":
            return await browser_control.browser_controller.play_youtube(args.get("query", "") or args.get("text", ""))
        if act == "play_spotify":
            return await browser_control.browser_controller.play_spotify(args.get("query", "") or args.get("text", ""))
        if act == "click_text":
            return await browser_control.browser_controller.click_text(args.get("text", "") or args.get("query", ""))
        if act == "extract_links":
            return await browser_control.browser_controller.extract_links()
        if act == "extract_text":
            return await browser_control.browser_controller.extract_page_text()
        if act == "click":
            return await browser_control.browser_controller.click_selector(args.get("selector", ""))
        if act == "fill":
            return await browser_control.browser_controller.fill_and_submit(
                args.get("selector", ""),
                args.get("text", ""),
            )
        if act == "screenshot":
            return await browser_control.browser_controller.capture_webpage_screenshot()
        if act == "download":
            return await browser_control.browser_controller.download_from_url(args.get("url", ""))
        return {"success": False, "error": f"Unknown browser action: {act}"}

    if tool_name == "communication_action":
        act = args.get("action", "open_platform")
        platform = args.get("platform", "whatsapp")
        if act == "open_platform":
            return await open_communication_platform(platform)
        if act == "draft_message":
            return await prepare_and_confirm_message(
                platform=platform,
                recipient=args.get("recipient", ""),
                content=args.get("content", ""),
                subject=args.get("subject", ""),
            )
        return {"success": False, "error": f"Unknown communication action: {act}"}

    if tool_name == "get_system_metrics":
        return get_system_snapshot(include_processes=True)

    if tool_name == "memory_operation":
        act = args.get("action", "search")
        if act == "save":
            return memory_agent.save_memory(
                category=args.get("category", "fact"),
                key=args.get("key", ""),
                value=args.get("value", ""),
            )
        if act == "search":
            return {
                "success": True,
                "memories": memory_agent.list_memories(
                    query=args.get("query", ""),
                    category=args.get("category"),
                ),
            }
        return {"success": False, "error": f"Unknown memory action: {act}"}

    if tool_name == "system_control":
        act = args.get("action", "")
        if act in ("volume_up", "volume_down", "set_volume", "mute", "play_pause", "next_track", "prev_track"):
            return system_controls.control_system_audio(act, args.get("value"))
        if act == "set_brightness":
            return system_controls.set_screen_brightness(int(args.get("value", 70)))
        if act == "get_clipboard":
            return system_controls.get_clipboard()
        if act == "set_clipboard":
            return system_controls.set_clipboard(args.get("text", ""))
        if act == "list_processes":
            return system_controls.list_processes(args.get("text", ""))
        if act == "find_apps":
            return {"success": True, "apps": app_launcher.find_installed_apps(args.get("text", ""))}
        if act in ("lock", "sleep", "restart", "shutdown"):
            return await system_controls.system_power_action(act)
        return {"success": False, "error": f"Unknown system_control action: {act}"}

    if tool_name == "safe_powershell_inspect":
        return await system_controls.run_system_powershell(args.get("command", ""))

    return {"success": False, "error": f"Unknown tool '{tool_name}'."}
