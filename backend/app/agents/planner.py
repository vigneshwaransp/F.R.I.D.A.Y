"""Intent Recognition Agent & Task Planning Agent."""

from __future__ import annotations

import re
from typing import Any, Dict, List


def recognize_intent(instruction: str) -> Dict[str, Any]:
    """Classify the user's primary intent and detect multi-step complexity."""
    text = (instruction or "").strip()
    lower = text.lower()

    if any(p in lower for p in ("friday stop", "emergency stop", "stop speaking", "cancel all")):
        return {"intent": "emergency_stop", "agent": "Orchestrator", "complex": False}

    if any(k in lower for k in ("screen", "what is on my", "displayed", "debug this error", "screenshot")):
        return {"intent": "screen_vision", "agent": "Desktop Automation Agent", "complex": True}

    if any(k in lower for k in ("whatsapp", "gmail", "email", "telegram", "draft a message", "send a message", "reply to")):
        return {"intent": "communication", "agent": "Communication Agent", "complex": True}

    if any(k in lower for k in ("cpu", "ram", "memory usage", "gpu", "vram", "battery", "overheating", "system performance", "processes", "disk")):
        return {"intent": "system_monitoring", "agent": "System Monitoring Agent", "complex": False}

    if any(k in lower for k in ("search", "google", "github", "browse", "website", "webpage", "documentation", "langgraph", "tutorials", "internships", "youtube", "play ", "click on")):
        return {"intent": "browser_automation", "agent": "Browser Automation Agent", "complex": True}

    if any(k in lower for k in ("folder", "file", "download", "organize", "duplicate", "pdf", "resume", "rename", "delete", "move ", "copy ")):
        return {"intent": "file_management", "agent": "File Management Agent", "complex": True}

    if any(k in lower for k in ("open ", "launch ", "close ", "minimize", "maximize", "switch to", "vs code", "notepad", "chrome", "spotify", "type ", "click ", "press ", "scroll ", "dev server", "volume", "mute", "brightness", "clipboard", "lock screen", "sleep", "restart", "shutdown", "pause", "next track")):
        is_multi = " and " in lower or "," in lower or " then " in lower
        return {"intent": "desktop_automation", "agent": "Desktop Automation Agent", "complex": is_multi}

    if any(k in lower for k in ("remember ", "my preference", "forget ", "memory")):
        return {"intent": "memory", "agent": "Memory Agent", "complex": False}

    return {"intent": "general_qa", "agent": "Main Orchestrator Agent", "complex": False}


def build_execution_plan(instruction: str, intent_info: Dict[str, Any]) -> List[Dict[str, str]]:
    """Generate a transparent, trackable execution plan for the UI and orchestrator."""
    intent = intent_info.get("intent", "general_qa")
    lower = instruction.lower()

    if intent == "desktop_automation" and "server" in lower:
        return [
            {"step": "Locate target project directory dynamically", "status": "pending"},
            {"step": "Open project in editor", "status": "pending"},
            {"step": "Start development server & monitor logs", "status": "pending"},
            {"step": "Verify startup and report outcome", "status": "pending"},
        ]

    if intent == "communication":
        return [
            {"step": "Identify platform, recipient, and message content", "status": "pending"},
            {"step": "Open platform and prepare draft", "status": "pending"},
            {"step": "Request explicit user send approval", "status": "pending"},
        ]

    if intent == "screen_vision":
        return [
            {"step": "Capture authorized desktop screenshot", "status": "pending"},
            {"step": "Inspect visible windows & UI context", "status": "pending"},
            {"step": "Analyze screen with vision model", "status": "pending"},
        ]

    if intent == "browser_automation":
        return [
            {"step": "Launch/focus Playwright browser", "status": "pending"},
            {"step": "Navigate or run search query", "status": "pending"},
            {"step": "Extract & summarize verified results", "status": "pending"},
        ]

    if intent == "file_management":
        return [
            {"step": "Validate target paths & permissions", "status": "pending"},
            {"step": "Execute file operation", "status": "pending"},
            {"step": "Verify filesystem result", "status": "pending"},
        ]

    if intent == "system_monitoring":
        return [
            {"step": "Collect read-only Windows & NVIDIA GPU telemetry", "status": "pending"},
            {"step": "Summarize system metrics", "status": "pending"},
        ]

    return [
        {"step": "Understand request & retrieve memory context", "status": "pending"},
        {"step": "Formulate and verify response", "status": "pending"},
    ]
