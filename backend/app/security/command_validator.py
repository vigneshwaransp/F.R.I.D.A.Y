"""Command allowlisting, PowerShell safety validation, and untrusted input guards."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class ValidationResult:
    allowed: bool
    reason: str
    requires_approval: bool = False


# Strict allowlist of read-only / safe Windows inspection PowerShell cmdlets
ALLOWED_POWERSHELL_PREFIXES: tuple[str, ...] = (
    "get-process",
    "get-service",
    "get-childitem",
    "get-item",
    "get-content",
    "get-location",
    "get-volume",
    "get-psdrive",
    "get-ciminstance",
    "get-computerinfo",
    "get-netadapter",
    "get-netipaddress",
    "get-startapps",
    "get-date",
    "test-path",
    "resolve-path",
)

# Patterns strictly forbidden in PowerShell commands
FORBIDDEN_PS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(invoke-expression|iex|invoke-webrequest|iwr|curl|wget)\b", re.IGNORECASE),
    re.compile(r"\b(remove-item|rm|del|erase|rmdir|rd|format-volume|clear-disk)\b", re.IGNORECASE),
    re.compile(r"\b(set-executionpolicy|new-service|reg\s+delete|reg\s+add|bcdedit)\b", re.IGNORECASE),
    re.compile(r"\b(net\s+user|net\s+localgroup|takeown|icacls|cipher\s+/w)\b", re.IGNORECASE),
    re.compile(r"\b(stop-computer|restart-computer|shutdown)\b", re.IGNORECASE),
    re.compile(r"-(enc|encodedcommand)\b", re.IGNORECASE),
    re.compile(r"[;&|`$]\s*\("),
    re.compile(r"\|\s*(iex|cmd|powershell|pwsh)\b", re.IGNORECASE),
)

# Sensitive file/system paths that FRIDAY must never overwrite or delete
PROTECTED_PATH_PREFIXES: tuple[str, ...] = (
    "c:\\windows",
    "c:\\program files",
    "c:\\program files (x86)",
    "c:\\programdata",
)

SECRET_MEMORY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"nvapi-[A-Za-z0-9\-_]{16,}"),
    re.compile(r"gsk_[A-Za-z0-9]{16,}"),
    re.compile(r"sk-fish-[A-Za-z0-9\-_]{12,}"),
    re.compile(
        r"(?:\b(?:api[_\s-]?key|password|passwd|secret[_\s-]?key|auth[_\s-]?token)\s*(?:=|:|is)\s*['\"]?[A-Za-z0-9_\-\.]{6,}['\"]?|\bbearer\s+[A-Za-z0-9\._-]{12,})",
        re.IGNORECASE,
    ),
)


def validate_powershell_command(command: str) -> ValidationResult:
    """Validate a PowerShell command against strict allowlists and forbidden patterns."""
    cmd = (command or "").strip()
    if not cmd:
        return ValidationResult(False, "Empty PowerShell command is not allowed.")

    for pat in FORBIDDEN_PS_PATTERNS:
        if pat.search(cmd):
            return ValidationResult(False, f"Blocked dangerous PowerShell pattern: {pat.pattern}")

    # Split pipeline segments and check the primary cmdlet
    first_segment = cmd.split("|")[0].strip().lower()
    if any(first_segment.startswith(prefix) for prefix in ALLOWED_POWERSHELL_PREFIXES):
        return ValidationResult(True, "Allowed read-only PowerShell cmdlet.", requires_approval=False)

    return ValidationResult(
        False,
        "PowerShell command is not on the allowlist. Use dedicated local automation tools instead.",
    )


def is_protected_system_path(target: str | Path) -> bool:
    """Return True if path points inside protected Windows OS directories."""
    try:
        resolved = str(Path(target).expanduser().resolve()).lower()
    except Exception:
        resolved = str(target).lower()
    return any(resolved.startswith(prefix) for prefix in PROTECTED_PATH_PREFIXES)


def contains_sensitive_secret(text: str) -> bool:
    """Return True if text appears to contain passwords, API keys, or auth tokens."""
    if not text:
        return False
    return any(pat.search(text) for pat in SECRET_MEMORY_PATTERNS)


def validate_safe_app_name(app_name: str, extra_allowed: Iterable[str] = ()) -> ValidationResult:
    """Ensure app launch request is clean and contains no shell injection metacharacters."""
    cleaned = (app_name or "").strip()
    if not cleaned:
        return ValidationResult(False, "Application name cannot be empty.")
    if any(ch in cleaned for ch in ("&", "|", ";", ">", "<", "`", "$", "\n", "\r")):
        return ValidationResult(False, "Application name contains disallowed shell metacharacters.")
    return ValidationResult(True, "Valid application identifier.")
