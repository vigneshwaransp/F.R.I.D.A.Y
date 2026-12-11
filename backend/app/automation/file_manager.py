"""Safe local file management: folders, search, PDF/doc reading, organization, and duplicate scan."""

from __future__ import annotations

import hashlib
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from pypdf import PdfReader

from app.security.command_validator import is_protected_system_path
from app.security.permissions import permission_manager


CATEGORY_MAP: Dict[str, set[str]] = {
    "Documents": {".pdf", ".docx", ".doc", ".txt", ".md", ".xlsx", ".csv", ".pptx"},
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"},
    "Code": {".py", ".ts", ".tsx", ".js", ".jsx", ".html", ".css", ".json", ".yaml", ".yml", ".sql"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Installers": {".exe", ".msi", ".msix"},
    "Media": {".mp3", ".wav", ".mp4", ".mkv", ".mov", ".flac"},
}


def resolve_user_path(raw_path: str) -> Path:
    """Resolve user-friendly shortcuts like 'Desktop/AI Research' or 'Downloads'."""
    text = (raw_path or "").strip()
    lower = text.lower()
    home = Path.home()
    shortcuts = {
        "desktop": home / "Desktop",
        "downloads": home / "Downloads",
        "documents": home / "Documents",
        "pictures": home / "Pictures",
    }
    for prefix, base in shortcuts.items():
        if lower == prefix:
            return base
        if lower.startswith(prefix + "/") or lower.startswith(prefix + "\\"):
            rel = text[len(prefix) + 1 :]
            return base / rel
    return Path(text).expanduser().resolve()


def create_folder(path: str) -> Dict[str, Any]:
    target = resolve_user_path(path)
    if is_protected_system_path(target):
        return {"success": False, "error": f"Refused to create folder inside protected OS path: {target}"}
    try:
        target.mkdir(parents=True, exist_ok=True)
        exists = target.exists() and target.is_dir()
        return {"success": exists, "path": str(target), "verified_exists": exists}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def search_files(
    query: str = "",
    root_dir: Optional[str] = None,
    extension: Optional[str] = None,
    limit: int = 40,
) -> Dict[str, Any]:
    """Search for files by filename substring or extension."""
    roots: List[Path]
    if root_dir:
        roots = [resolve_user_path(root_dir)]
    else:
        import psutil

        roots = [
            Path.home() / "Desktop",
            Path.home() / "Documents",
            Path.home() / "Downloads",
        ]
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts.lower():
                continue
            p = Path(part.mountpoint)
            if p.exists() and p not in roots and p != Path("C:\\"):
                roots.append(p)

    q = (query or "").strip().lower()
    ext = (extension or "").strip().lower()
    if ext and not ext.startswith("."):
        ext = "." + ext

    skip_dirs = {"node_modules", ".git", "venv", ".venv", "__pycache__", ".next", "WindowsApps"}
    matches: List[Dict[str, Any]] = []
    seen: set[str] = set()

    for root in roots:
        if not root.exists():
            continue
        try:
            for item in root.rglob("*"):
                if any(part in skip_dirs for part in item.parts):
                    continue
                if not item.is_file():
                    continue
                if ext and item.suffix.lower() != ext:
                    continue
                if q and q not in item.name.lower() and q not in str(item.parent).lower():
                    continue
                resolved_str = str(item.resolve())
                if resolved_str in seen:
                    continue
                seen.add(resolved_str)
                matches.append(
                    {
                        "name": item.name,
                        "path": resolved_str,
                        "size_bytes": item.stat().st_size,
                    }
                )
                if len(matches) >= limit:
                    return {"success": True, "count": len(matches), "files": matches}
        except (PermissionError, OSError):
            continue

    return {"success": True, "count": len(matches), "files": matches}


def read_document(path: str, max_chars: int = 12000) -> Dict[str, Any]:
    """Read text content from a local text/code file or PDF document."""
    target = resolve_user_path(path)
    if not target.exists() or not target.is_file():
        return {"success": False, "error": f"File not found: {target}"}

    try:
        if target.suffix.lower() == ".pdf":
            reader = PdfReader(str(target))
            pages_text: List[str] = []
            for idx, page in enumerate(reader.pages[:25]):
                txt = page.extract_text() or ""
                if txt.strip():
                    pages_text.append(f"[Page {idx + 1}]\n{txt.strip()}")
            full = "\n\n".join(pages_text)
            return {
                "success": True,
                "path": str(target),
                "pages": len(reader.pages),
                "truncated": len(full) > max_chars,
                "content": full[:max_chars],
            }

        raw = target.read_text(encoding="utf-8", errors="replace")
        return {
            "success": True,
            "path": str(target),
            "truncated": len(raw) > max_chars,
            "content": raw[:max_chars],
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


async def rename_file(src_path: str, new_name: str) -> Dict[str, Any]:
    src = resolve_user_path(src_path)
    if not src.exists():
        return {"success": False, "error": f"Source not found: {src}"}
    dst = src.parent / new_name
    if is_protected_system_path(src) or is_protected_system_path(dst):
        return {"success": False, "error": "Cannot modify protected OS paths."}

    if dst.exists():
        approved = await permission_manager.request_approval(
            approval_type="overwrite_file",
            title="Confirm File Overwrite",
            summary=f"Rename '{src.name}' to '{dst.name}' and overwrite existing file?",
            details={"source": str(src), "destination": str(dst)},
        )
        if not approved:
            return {"success": False, "error": "Overwrite cancelled by user."}

    src.rename(dst)
    return {"success": True, "old_path": str(src), "new_path": str(dst)}


async def move_file(src_path: str, dst_path: str) -> Dict[str, Any]:
    src = resolve_user_path(src_path)
    dst = resolve_user_path(dst_path)
    if not src.exists():
        return {"success": False, "error": f"Source not found: {src}"}
    if dst.is_dir():
        dst = dst / src.name
    if is_protected_system_path(src) or is_protected_system_path(dst):
        return {"success": False, "error": "Cannot modify protected OS paths."}

    if dst.exists():
        approved = await permission_manager.request_approval(
            approval_type="overwrite_file",
            title="Confirm File Overwrite",
            summary=f"Move '{src.name}' to '{dst}' and overwrite existing file?",
            details={"source": str(src), "destination": str(dst)},
        )
        if not approved:
            return {"success": False, "error": "Move overwrite cancelled by user."}

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return {"success": True, "source": str(src), "destination": str(dst)}


async def copy_file(src_path: str, dst_path: str) -> Dict[str, Any]:
    src = resolve_user_path(src_path)
    dst = resolve_user_path(dst_path)
    if not src.exists():
        return {"success": False, "error": f"Source not found: {src}"}
    if dst.is_dir():
        dst = dst / src.name
    if is_protected_system_path(dst):
        return {"success": False, "error": "Cannot write to protected OS paths."}

    if dst.exists():
        approved = await permission_manager.request_approval(
            approval_type="overwrite_file",
            title="Confirm File Overwrite",
            summary=f"Copy '{src.name}' to '{dst}' and overwrite existing file?",
            details={"source": str(src), "destination": str(dst)},
        )
        if not approved:
            return {"success": False, "error": "Copy overwrite cancelled by user."}

    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)
    return {"success": True, "source": str(src), "destination": str(dst)}


async def delete_file(path: str) -> Dict[str, Any]:
    target = resolve_user_path(path)
    if not target.exists():
        return {"success": False, "error": f"Target not found: {target}"}
    if is_protected_system_path(target):
        return {"success": False, "error": f"Refused to delete protected system path: {target}"}

    approved = await permission_manager.request_approval(
        approval_type="delete_file",
        title="Confirm File Deletion",
        summary=f"Permanently delete '{target.name}' at {target}?",
        details={"path": str(target), "is_dir": target.is_dir()},
    )
    if not approved:
        return {"success": False, "error": "Deletion cancelled by user."}

    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    return {"success": True, "deleted": str(target)}


def organize_folder(folder_path: str = "Downloads", extension_filter: Optional[str] = None) -> Dict[str, Any]:
    """Organize top-level files in a folder into category subfolders without overwriting."""
    root = resolve_user_path(folder_path)
    if not root.exists() or not root.is_dir():
        return {"success": False, "error": f"Folder not found: {root}"}
    if is_protected_system_path(root):
        return {"success": False, "error": "Refused to organize protected OS folder."}

    moved: List[Dict[str, str]] = []
    ext_filter = extension_filter.lower() if extension_filter else None
    if ext_filter and not ext_filter.startswith("."):
        ext_filter = "." + ext_filter

    for item in root.iterdir():
        if not item.is_file():
            continue
        suffix = item.suffix.lower()
        if ext_filter and suffix != ext_filter:
            continue

        dest_cat = "Other"
        for cat, exts in CATEGORY_MAP.items():
            if suffix in exts:
                dest_cat = cat
                break

        dest_dir = root / dest_cat
        dest_dir.mkdir(exist_ok=True)
        dest_file = dest_dir / item.name
        if dest_file.exists():
            # Never silently overwrite — add numeric suffix
            stem = item.stem
            counter = 1
            while dest_file.exists():
                dest_file = dest_dir / f"{stem}_{counter}{suffix}"
                counter += 1
        shutil.move(str(item), str(dest_file))
        moved.append({"file": item.name, "folder": dest_cat})

    return {
        "success": True,
        "folder": str(root),
        "moved_count": len(moved),
        "moved_sample": moved[:20],
    }


def find_duplicate_files(folder_path: str = "Downloads") -> Dict[str, Any]:
    """Identify duplicate files inside a folder using size pre-filtering + SHA-256."""
    root = resolve_user_path(folder_path)
    if not root.exists() or not root.is_dir():
        return {"success": False, "error": f"Folder not found: {root}"}

    by_size: Dict[int, List[Path]] = defaultdict(list)
    for item in root.rglob("*"):
        if item.is_file():
            try:
                by_size[item.stat().st_size].append(item)
            except OSError:
                continue

    duplicates: List[List[str]] = []
    for size, files in by_size.items():
        if len(files) < 2 or size == 0:
            continue
        by_hash: Dict[str, List[str]] = defaultdict(list)
        for f in files:
            try:
                h = hashlib.sha256()
                with f.open("rb") as fh:
                    while chunk := fh.read(65536):
                        h.update(chunk)
                by_hash[h.hexdigest()].append(str(f))
            except OSError:
                continue
        for group in by_hash.values():
            if len(group) > 1:
                duplicates.append(group)

    return {
        "success": True,
        "folder": str(root),
        "duplicate_groups": len(duplicates),
        "duplicates": duplicates[:25],
    }
