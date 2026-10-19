"""Conversation and message history store with export support."""

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager, db

logger = get_logger("storage.conversations")


class ConversationManager:
    """Manages conversations and messages in SQLite."""

    def __init__(self, db_manager: DatabaseManager | None = None) -> None:
        self.db = db_manager or db

    async def create_conversation(self, title: str = "New Session") -> dict[str, Any]:
        """Create a new conversation session."""
        conv_id = f"conv-{uuid.uuid4().hex[:8]}"
        now_iso = datetime.now(UTC).isoformat()
        sql = "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?);"
        await self.db.execute_query(sql, (conv_id, title.strip(), now_iso, now_iso))
        return {
            "id": conv_id,
            "title": title.strip(),
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    async def get_or_create_default_conversation(self) -> dict[str, Any]:
        """Fetch the most recent conversation or create a default session."""
        row = await self.db.fetch_one(
            "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT 1;"
        )
        if row:
            return {
                "id": str(row["id"]),
                "title": str(row["title"]),
                "created_at": str(row["created_at"]),
                "updated_at": str(row["updated_at"]),
            }
        return await self.create_conversation("Main Terminal Session")

    async def add_message(
        self,
        conversation_id: str,
        sender: str,
        text: str,
        is_streaming: bool = False,
    ) -> dict[str, Any]:
        """Store a message in the conversation thread."""
        msg_id = f"msg-{uuid.uuid4().hex[:10]}"
        now_iso = datetime.now(UTC).isoformat()

        sql = """
        INSERT INTO messages (id, conversation_id, sender, text, timestamp, is_streaming)
        VALUES (?, ?, ?, ?, ?, ?);
        """
        await self.db.execute_query(
            sql, (msg_id, conversation_id, sender, text, now_iso, 1 if is_streaming else 0)
        )

        # Update conversation updated_at
        await self.db.execute_query(
            "UPDATE conversations SET updated_at = ? WHERE id = ?;", (now_iso, conversation_id)
        )

        return {
            "id": msg_id,
            "conversation_id": conversation_id,
            "sender": sender,
            "text": text,
            "timestamp": now_iso,
            "is_streaming": is_streaming,
        }

    async def get_messages(self, conversation_id: str, limit: int = 100) -> list[dict[str, Any]]:
        """Retrieve recent messages for a conversation ordered chronologically."""
        sql = """
        SELECT * FROM messages
        WHERE conversation_id = ?
        ORDER BY timestamp ASC
        LIMIT ?;
        """
        rows = await self.db.fetch_all(sql, (conversation_id, limit))
        return [
            {
                "id": str(r["id"]),
                "conversation_id": str(r["conversation_id"]),
                "sender": str(r["sender"]),
                "text": str(r["text"]),
                "timestamp": str(r["timestamp"]),
                "is_streaming": bool(r["is_streaming"]),
            }
            for r in rows
        ]

    async def list_conversations(self, limit: int = 20) -> list[dict[str, Any]]:
        """List recent conversation sessions."""
        sql = "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?;"
        rows = await self.db.fetch_all(sql, (limit,))
        return [
            {
                "id": str(r["id"]),
                "title": str(r["title"]),
                "created_at": str(r["created_at"]),
                "updated_at": str(r["updated_at"]),
            }
            for r in rows
        ]

    async def export_conversation_json(self, conversation_id: str) -> str:
        """Export conversation metadata and messages to formatted JSON."""
        conv = await self.db.fetch_one(
            "SELECT * FROM conversations WHERE id = ?;", (conversation_id,)
        )
        if not conv:
            return json.dumps({"error": "Conversation not found"})

        messages = await self.get_messages(conversation_id, limit=500)
        payload = {
            "conversation": dict(conv),
            "messages": messages,
            "exported_at": datetime.now(UTC).isoformat(),
        }
        return json.dumps(payload, indent=2)

    async def clear_all_conversations(self) -> int:
        """Purge all conversations and cascaded messages."""
        count_row = await self.db.fetch_one("SELECT COUNT(*) as cnt FROM conversations;")
        count = int(count_row["cnt"]) if count_row else 0
        await self.db.execute_query("DELETE FROM conversations;")
        return count


conversation_manager = ConversationManager()
