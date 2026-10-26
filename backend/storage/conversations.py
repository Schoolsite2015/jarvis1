"""Conversation and message history store with export support."""

import base64
import json
import os
import uuid
from datetime import UTC, datetime
from typing import Any, cast

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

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
        ORDER BY timestamp DESC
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
            for r in reversed(rows)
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

    async def search_conversations(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Search across conversation message history."""
        cleaned = query.strip()
        if not cleaned:
            return []
        sql = """
        SELECT m.id, m.conversation_id, m.sender, m.text, m.timestamp, c.title
        FROM messages m
        JOIN conversations c ON m.conversation_id = c.id
        WHERE m.text LIKE ?
        ORDER BY m.timestamp DESC
        LIMIT ?;
        """
        rows = await self.db.fetch_all(sql, (f"%{cleaned}%", limit))
        return [
            {
                "message_id": str(r["id"]),
                "conversation_id": str(r["conversation_id"]),
                "title": str(r["title"]),
                "sender": str(r["sender"]),
                "snippet": str(r["text"])[:200],
                "timestamp": str(r["timestamp"]),
            }
            for r in rows
        ]

    async def generate_title(self, conversation_id: str) -> str:
        """Derive a clean conversation session title from initial user message."""
        messages = await self.get_messages(conversation_id, limit=5)
        user_msgs = [m["text"] for m in messages if m["sender"] == "user"]
        if not user_msgs:
            return "Terminal Session"
        first = user_msgs[0].strip()
        # Clean special chars and truncate
        title = first.split("\n")[0][:40].strip()
        if len(first) > 40:
            title += "..."
        await self.db.execute_query(
            "UPDATE conversations SET title = ? WHERE id = ?;", (title, conversation_id)
        )
        return str(title)

    async def summarize_conversation(self, conversation_id: str) -> str:
        """Generate a concise textual digest for long conversational histories."""
        messages = await self.get_messages(conversation_id, limit=50)
        if not messages:
            return "No messages in conversation to summarize."

        lines = [f"Conversation Summary ({len(messages)} messages):"]
        user_turns = [m["text"] for m in messages if m["sender"] == "user"]
        for idx, u in enumerate(user_turns[:5], 1):
            lines.append(f"- Topic {idx}: {u[:80]}")
        return "\n".join(lines)

    async def export_conversation_encrypted(
        self, conversation_id: str, passphrase: str, iterations: int = 600_000
    ) -> dict[str, Any]:
        """Export conversation encrypted with standard AES-256-GCM using cryptography library.

        Uses PBKDF2-HMAC-SHA256 with 600,000 iterations and embeds KDF parameters in export header.
        """
        raw_json = await self.export_conversation_json(conversation_id)
        if "error" in raw_json:
            return {"error": "Conversation not found"}

        plaintext = raw_json.encode("utf-8")
        salt = os.urandom(16)
        nonce = os.urandom(12)

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iterations,
        )
        key = kdf.derive(passphrase.encode("utf-8"))
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)

        return {
            "format": "jarvis-encrypted-aes-256-gcm-v2",
            "crypto_library": "cryptography.hazmat.primitives.ciphers.aead.AESGCM",
            "kdf": {
                "algorithm": "PBKDF2-HMAC-SHA256",
                "iterations": iterations,
                "salt_bytes": len(salt),
                "key_length": 32,
            },
            "salt": base64.b64encode(salt).decode("ascii"),
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
            "exported_at": datetime.now(UTC).isoformat(),
        }

    def decrypt_conversation_export(
        self, payload: dict[str, Any], passphrase: str
    ) -> dict[str, Any]:
        """Verify and decrypt an AES-256-GCM encrypted conversation export payload."""
        try:
            salt = base64.b64decode(payload["salt"])
            nonce = base64.b64decode(payload["nonce"])
            ciphertext = base64.b64decode(payload["ciphertext"])

            # Read iterations from header with fallback to 100,000 for legacy exports
            kdf_meta = payload.get("kdf", {})
            iterations = int(kdf_meta.get("iterations", 100_000))
            if iterations > 2_000_000 or iterations < 10_000:
                return {
                    "error": f"Security refusal: KDF iterations ({iterations}) out of safe bounds (10,000 - 2,000,000)."
                }

            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=iterations,
            )
            key = kdf.derive(passphrase.encode("utf-8"))
            aesgcm = AESGCM(key)
            plaintext = aesgcm.decrypt(nonce, ciphertext, None)

            result = json.loads(plaintext.decode("utf-8"))
            return cast(dict[str, Any], result)
        except Exception as e:
            return {"error": f"Decryption failed: {e}"}

    async def clear_all_conversations(self) -> int:
        """Purge all conversations and cascaded messages."""
        count_row = await self.db.fetch_one("SELECT COUNT(*) as cnt FROM conversations;")
        count = int(count_row["cnt"]) if count_row else 0
        await self.db.execute_query("DELETE FROM conversations;")
        return count


conversation_manager = ConversationManager()
