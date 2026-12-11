"""Permission gate, approval workflow, action history logging, and Emergency Stop controller."""

from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, Optional

from app.config import logger, settings
from app.database.database import get_db
from app.database.models import ActionLog, PendingApproval


EventBroadcaster = Callable[[Dict[str, Any]], Awaitable[None]]


class EmergencyStopError(RuntimeError):
    """Raised when the global Emergency Stop ('Friday, stop.') aborts a task."""


class EmergencyStopController:
    """Coordinates immediate interruption of speech and all active automation tasks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        self._active_tasks: set[asyncio.Task[Any]] = set()
        self._stop_callbacks: list[Callable[[], None]] = []

    def register_callback(self, cb: Callable[[], None]) -> None:
        with self._lock:
            self._stop_callbacks.append(cb)

    def register_task(self, task: asyncio.Task[Any]) -> None:
        with self._lock:
            self._active_tasks.add(task)
        task.add_done_callback(lambda t: self._unregister_task(t))

    def _unregister_task(self, task: asyncio.Task[Any]) -> None:
        with self._lock:
            self._active_tasks.discard(task)

    def is_stopped(self) -> bool:
        return self._stopped.is_set()

    def clear(self) -> None:
        self._stopped.clear()

    def check_or_raise(self) -> None:
        if self._stopped.is_set():
            raise EmergencyStopError("Execution halted by global emergency stop.")

    def trigger_stop(self) -> Dict[str, Any]:
        """Halt audio playback, invoke stop callbacks, and cancel pending async tasks."""
        self._stopped.set()
        cancelled_count = 0
        with self._lock:
            callbacks = list(self._stop_callbacks)
            tasks = list(self._active_tasks)

        for cb in callbacks:
            try:
                cb()
            except Exception as exc:
                logger.warning("Emergency stop callback error: %s", exc)

        for task in tasks:
            if not task.done():
                task.cancel()
                cancelled_count += 1

        logger.warning("EMERGENCY STOP triggered (cancelled %d tasks)", cancelled_count)
        return {"stopped": True, "cancelled_tasks": cancelled_count}


emergency_stop = EmergencyStopController()


class PermissionManager:
    """Enforces human-in-the-loop approvals for risky actions and logs every tool call."""

    HIGH_RISK_TYPES = {
        "delete_file",
        "overwrite_file",
        "send_message",
        "send_email",
        "install_software",
        "financial_transaction",
        "admin_action",
        "restricted_powershell",
    }

    def __init__(self) -> None:
        self._waiters: Dict[str, asyncio.Event] = {}
        self._decisions: Dict[str, bool] = {}
        self._broadcaster: Optional[EventBroadcaster] = None

    def set_broadcaster(self, broadcaster: EventBroadcaster) -> None:
        self._broadcaster = broadcaster

    async def _emit(self, payload: Dict[str, Any]) -> None:
        if self._broadcaster:
            try:
                await self._broadcaster(payload)
            except Exception as exc:
                logger.debug("Broadcaster error: %s", exc)

    async def request_approval(
        self,
        approval_type: str,
        title: str,
        summary: str,
        details: Dict[str, Any],
        timeout_seconds: float = 180.0,
    ) -> bool:
        """Create a pending approval in SQLite, notify the UI, and wait for user decision."""
        emergency_stop.check_or_raise()

        approval_id = str(uuid.uuid4())[:12]
        event = asyncio.Event()
        self._waiters[approval_id] = event

        with get_db() as db:
            db.add(
                PendingApproval(
                    id=approval_id,
                    approval_type=approval_type,
                    title=title,
                    summary=summary,
                    details_json=json.dumps(details, ensure_ascii=False),
                    status="pending",
                )
            )

        await self._emit(
            {
                "type": "approval_required",
                "approval": {
                    "id": approval_id,
                    "approval_type": approval_type,
                    "title": title,
                    "summary": summary,
                    "details": details,
                    "status": "pending",
                },
            }
        )

        try:
            start = time.monotonic()
            while not event.is_set():
                if emergency_stop.is_stopped():
                    self.resolve_approval(approval_id, approved=False, status="cancelled")
                    raise EmergencyStopError("Approval cancelled by emergency stop.")
                if time.monotonic() - start > timeout_seconds:
                    self.resolve_approval(approval_id, approved=False, status="expired")
                    return False
                try:
                    await asyncio.wait_for(event.wait(), timeout=0.4)
                except asyncio.TimeoutError:
                    continue
            return self._decisions.get(approval_id, False)
        finally:
            self._waiters.pop(approval_id, None)
            self._decisions.pop(approval_id, None)

    def resolve_approval(self, approval_id: str, approved: bool, status: Optional[str] = None) -> bool:
        """Resolve a pending approval from the UI or voice confirmation."""
        final_status = status or ("approved" if approved else "rejected")
        with get_db() as db:
            row = db.get(PendingApproval, approval_id)
            if not row:
                return False
            row.status = final_status
            row.resolved_at = datetime.now(timezone.utc)

        self._decisions[approval_id] = approved
        waiter = self._waiters.get(approval_id)
        if waiter:
            waiter.set()
        return True

    def cancel_all_pending(self) -> int:
        """Reject all currently waiting approvals (e.g. during Emergency Stop)."""
        count = 0
        for approval_id in list(self._waiters.keys()):
            if self.resolve_approval(approval_id, approved=False, status="cancelled"):
                count += 1
        return count

    def list_pending(self) -> list[Dict[str, Any]]:
        with get_db() as db:
            rows = (
                db.query(PendingApproval)
                .filter(PendingApproval.status == "pending")
                .order_by(PendingApproval.created_at.desc())
                .all()
            )
            return [
                {
                    "id": r.id,
                    "approval_type": r.approval_type,
                    "title": r.title,
                    "summary": r.summary,
                    "details": json.loads(r.details_json or "{}"),
                    "status": r.status,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]

    def log_action(
        self,
        action_type: str,
        tool_name: str,
        arguments: Dict[str, Any],
        permission_status: str,
        outcome: str,
        success: bool,
        duration_ms: int,
    ) -> None:
        """Persist an audit trail entry for every executed or blocked action."""
        try:
            with get_db() as db:
                db.add(
                    ActionLog(
                        action_type=action_type,
                        tool_name=tool_name,
                        arguments_json=json.dumps(arguments, ensure_ascii=False)[:4000],
                        permission_status=permission_status,
                        outcome=outcome[:4000],
                        success=success,
                        duration_ms=duration_ms,
                    )
                )
        except Exception as exc:
            logger.warning("Failed to write action log: %s", exc)

    def verify_admin_pin(self, pin: Optional[str]) -> bool:
        """Verify local admin PIN for sensitive settings changes if configured."""
        configured = (settings.FRIDAY_ADMIN_PIN or "").strip()
        if not configured:
            return True
        return (pin or "").strip() == configured


permission_manager = PermissionManager()
emergency_stop.register_callback(permission_manager.cancel_all_pending)
