"""Memory Agent: persistent short-term conversation history and long-term approved memory."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy import or_

from app.database.database import get_db
from app.database.models import ActionLog, ConversationMessage, MemoryEntry
from app.security.command_validator import contains_sensitive_secret


class MemoryAgent:
    """Manages short-term conversational context and long-term user-approved memories."""

    def add_message(
        self,
        role: str,
        content: str,
        session_id: str = "default",
        intent: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> int:
        safe_content = content
        if contains_sensitive_secret(safe_content):
            safe_content = "[Message redacted from persistent memory due to sensitive credential pattern]"

        with get_db() as db:
            msg = ConversationMessage(
                session_id=session_id,
                role=role,
                content=safe_content,
                intent=intent,
                metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
            )
            db.add(msg)
            db.flush()
            return msg.id

    def get_recent_messages(self, session_id: str = "default", limit: int = 20) -> List[Dict[str, Any]]:
        with get_db() as db:
            rows = (
                db.query(ConversationMessage)
                .filter(ConversationMessage.session_id == session_id)
                .order_by(ConversationMessage.id.desc())
                .limit(limit)
                .all()
            )
            rows.reverse()
            return [
                {
                    "id": r.id,
                    "role": r.role,
                    "content": r.content,
                    "intent": r.intent,
                    "metadata": json.loads(r.metadata_json or "{}"),
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]

    def clear_conversation(self, session_id: str = "default") -> int:
        with get_db() as db:
            deleted = (
                db.query(ConversationMessage)
                .filter(ConversationMessage.session_id == session_id)
                .delete()
            )
            return int(deleted)

    def save_memory(
        self,
        category: str,
        key: str,
        value: str,
        approved: bool = True,
    ) -> Dict[str, Any]:
        if contains_sensitive_secret(key) or contains_sensitive_secret(value):
            return {
                "success": False,
                "error": "Refused to store passwords, API keys, or tokens in persistent memory.",
            }

        cat = (category or "fact").strip().lower()
        k = key.strip()
        v = value.strip()
        if not k or not v:
            return {"success": False, "error": "Memory key and value cannot be empty."}

        with get_db() as db:
            existing = (
                db.query(MemoryEntry)
                .filter(MemoryEntry.category == cat, MemoryEntry.key == k)
                .first()
            )
            if existing:
                existing.value = v
                existing.approved = approved
                existing.usage_count += 1
                db.flush()
                return {"success": True, "id": existing.id, "updated": True, "category": cat, "key": k, "value": v}

            entry = MemoryEntry(category=cat, key=k, value=v, approved=approved)
            db.add(entry)
            db.flush()
            return {"success": True, "id": entry.id, "updated": False, "category": cat, "key": k, "value": v}

    def list_memories(self, query: str = "", category: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with get_db() as db:
            q = db.query(MemoryEntry)
            if category:
                q = q.filter(MemoryEntry.category == category.strip().lower())
            if query.strip():
                like = f"%{query.strip()}%"
                q = q.filter(or_(MemoryEntry.key.ilike(like), MemoryEntry.value.ilike(like)))
            rows = q.order_by(MemoryEntry.updated_at.desc()).limit(limit).all()
            return [
                {
                    "id": r.id,
                    "category": r.category,
                    "key": r.key,
                    "value": r.value,
                    "approved": r.approved,
                    "usage_count": r.usage_count,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                }
                for r in rows
            ]

    def update_memory(self, memory_id: int, value: str, key: Optional[str] = None) -> Dict[str, Any]:
        if contains_sensitive_secret(value) or (key and contains_sensitive_secret(key)):
            return {"success": False, "error": "Cannot store sensitive credentials in memory."}
        with get_db() as db:
            row = db.get(MemoryEntry, memory_id)
            if not row:
                return {"success": False, "error": f"Memory ID {memory_id} not found."}
            row.value = value.strip()
            if key:
                row.key = key.strip()
            db.flush()
            return {"success": True, "id": row.id, "key": row.key, "value": row.value}

    def delete_memory(self, memory_id: int) -> bool:
        with get_db() as db:
            row = db.get(MemoryEntry, memory_id)
            if not row:
                return False
            db.delete(row)
            return True

    def retrieve_context_prompt(self, user_query: str) -> str:
        """Build a concise approved long-term memory context snippet for Groq."""
        all_approved = [m for m in self.list_memories(limit=30) if m["approved"]]
        if not all_approved:
            return ""
        lines = [f"- [{m['category']}] {m['key']}: {m['value']}" for m in all_approved[:15]]
        return "Known user preferences & persistent memory:\n" + "\n".join(lines)

    def get_recent_actions(self, limit: int = 25) -> List[Dict[str, Any]]:
        with get_db() as db:
            rows = db.query(ActionLog).order_by(ActionLog.id.desc()).limit(limit).all()
            return [
                {
                    "id": r.id,
                    "action_type": r.action_type,
                    "tool_name": r.tool_name,
                    "permission_status": r.permission_status,
                    "outcome": r.outcome[:300],
                    "success": r.success,
                    "duration_ms": r.duration_ms,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]


memory_agent = MemoryAgent()
