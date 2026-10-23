"""Tests for JARVIS Storage: SQLite WAL mode, migrations, FTS5 memory,
sensitive data refusal, and tasks.
"""

from pathlib import Path

import pytest

from backend.storage.audit import AuditManager
from backend.storage.conversations import ConversationManager
from backend.storage.database import DatabaseManager
from backend.storage.memories import (
    MemoryManager,
    SensitiveDataRefusalError,
    detect_sensitive_data,
)
from backend.storage.migrations import MigrationRunner
from backend.storage.settings_store import SettingsStore
from backend.storage.tasks import TaskManager


@pytest.fixture
def temp_db(tmp_path: Path) -> DatabaseManager:
    """Fixture providing an isolated SQLite database instance."""
    db_file = tmp_path / "jarvis_test.db"
    return DatabaseManager(db_file)


@pytest.mark.asyncio
async def test_database_wal_mode_and_pragmas(temp_db: DatabaseManager):
    """Verify SQLite WAL mode, foreign keys, and busy timeout."""
    with temp_db.get_connection() as con:
        cur = con.cursor()

        cur.execute("PRAGMA journal_mode;")
        journal_mode = cur.fetchone()[0]
        assert journal_mode.lower() == "wal"

        cur.execute("PRAGMA foreign_keys;")
        foreign_keys = cur.fetchone()[0]
        assert foreign_keys == 1

        cur.execute("PRAGMA busy_timeout;")
        busy_timeout = cur.fetchone()[0]
        assert busy_timeout == 5000


@pytest.mark.asyncio
async def test_migration_runner(tmp_path: Path):
    """Verify migration runner applies initial schema."""
    raw_db = DatabaseManager(tmp_path / "migration_test.db", auto_migrate=False)
    runner = MigrationRunner(raw_db)
    applied = await runner.run_migrations()
    assert len(applied) >= 1
    assert "0001_initial_schema" in applied[0]

    # Re-running migrations should be idempotent
    applied_again = await runner.run_migrations()
    assert len(applied_again) == 0

    # Verify tables exist
    tables = await raw_db.fetch_all("SELECT name FROM sqlite_master WHERE type='table';")
    table_names = {t["name"] for t in tables}
    assert "conversations" in table_names
    assert "messages" in table_names
    assert "memories" in table_names
    assert "memories_fts" in table_names
    assert "tasks" in table_names
    assert "audit_logs" in table_names
    assert "settings" in table_names


@pytest.mark.asyncio
async def test_database_backup(temp_db: DatabaseManager):
    """Verify atomic snapshot backup creates a valid file on disk."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()

    backup_path = await temp_db.create_backup()
    assert backup_path.exists()
    assert backup_path.stat().st_size > 0


@pytest.mark.asyncio
async def test_memory_creation_and_fts5_search(temp_db: DatabaseManager):
    """Verify user memory storage and FTS5 keyword retrieval."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    mem = MemoryManager(temp_db)

    # 1. Create memories
    await mem.create_memory(
        content="User prefers dark cyberpunk HUD aesthetic and Hinglish language",
        category="preferences",
    )
    await mem.create_memory(
        content="Hardware setup: Intel Core i5-12400F with 16GB RAM and no CUDA",
        category="hardware",
    )

    # 2. Search via FTS5
    results_hud = await mem.search_memories("cyberpunk HUD", limit=5)
    assert len(results_hud) >= 1
    assert "cyberpunk HUD" in results_hud[0]["content"]

    results_hw = await mem.search_memories("i5-12400F CPU", limit=5)
    assert len(results_hw) >= 1
    assert "Intel Core i5-12400F" in results_hw[0]["content"]


@pytest.mark.asyncio
async def test_sensitive_data_refusal(temp_db: DatabaseManager):
    """Verify that credentials, API keys, OTPs, cards, and secrets are strictly rejected."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    mem = MemoryManager(temp_db)

    # 1. Password detection
    assert detect_sensitive_data("my password is secret12345") is not None
    with pytest.raises(SensitiveDataRefusalError):
        await mem.create_memory("User password = supersecretpass999")

    # 2. API Key detection
    assert detect_sensitive_data("sk-1234567890abcdef1234567890abcdef") is not None
    with pytest.raises(SensitiveDataRefusalError):
        await mem.create_memory("My OpenAI key is sk-1234567890abcdef1234567890abcdef")

    # 3. Credit Card detection
    assert detect_sensitive_data("Card: 4532 1234 5678 9012") is not None
    with pytest.raises(SensitiveDataRefusalError):
        await mem.create_memory("Card number: 4532 1234 5678 9012")

    # 4. OTP detection
    assert detect_sensitive_data("Your verification code is 849201") is not None
    with pytest.raises(SensitiveDataRefusalError):
        await mem.create_memory("Bank OTP code: 849201")

    # 5. Private Key detection
    with pytest.raises(SensitiveDataRefusalError):
        await mem.create_memory("-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA0...")


@pytest.mark.asyncio
async def test_memory_forget_everything(temp_db: DatabaseManager):
    """Verify emergency purge wipes all memories and FTS5 indexes."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    mem = MemoryManager(temp_db)

    await mem.create_memory("First memory item")
    await mem.create_memory("Second memory item")
    initial_list = await mem.list_memories()
    assert len(initial_list) == 2

    wiped = await mem.forget_all_memories()
    assert wiped == 2

    after_list = await mem.list_memories()
    assert len(after_list) == 0

    search_after = await mem.search_memories("First")
    assert len(search_after) == 0


@pytest.mark.asyncio
async def test_task_manager_lifecycle(temp_db: DatabaseManager):
    """Verify task creation, listing, status toggle, and deletion."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    tm = TaskManager(temp_db)

    # Create task
    task = await tm.create_task(
        title="Check system logs",
        description="Verify zero errors in backend",
        priority="high",
        tier="T1",
    )
    assert task["status"] == "pending"
    assert task["priority"] == "high"

    # List tasks
    all_tasks = await tm.list_tasks()
    assert len(all_tasks) == 1
    assert all_tasks[0]["title"] == "Check system logs"

    # Toggle task status
    toggled = await tm.toggle_task_status(task["id"])
    assert toggled is not None
    assert toggled["status"] == "completed"

    # Toggle back to pending
    toggled_again = await tm.toggle_task_status(task["id"])
    assert toggled_again is not None
    assert toggled_again["status"] == "pending"

    # Delete task
    deleted = await tm.delete_task(task["id"])
    assert deleted is True
    assert len(await tm.list_tasks()) == 0


@pytest.mark.asyncio
async def test_conversation_manager_and_export(temp_db: DatabaseManager):
    """Verify conversation threading, message storage, and JSON export."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    cm = ConversationManager(temp_db)

    conv = await cm.create_conversation("Terminal Test")
    await cm.add_message(conv["id"], "user", "Status check")
    await cm.add_message(conv["id"], "assistant", "All systems nominal.")

    messages = await cm.get_messages(conv["id"])
    assert len(messages) == 2
    assert messages[0]["sender"] == "user"
    assert messages[1]["text"] == "All systems nominal."

    # Test plain export
    exported_json = await cm.export_conversation_json(conv["id"])
    assert "Terminal Test" in exported_json
    assert "All systems nominal." in exported_json

    # Test AES-256-GCM encrypted export and decryption via cryptography library (600,000 iterations)
    passphrase = "correct_horse_battery_staple_123!"
    enc_export = await cm.export_conversation_encrypted(conv["id"], passphrase)
    assert enc_export["format"] == "jarvis-encrypted-aes-256-gcm-v2"
    assert "cryptography" in enc_export["crypto_library"]
    assert enc_export["kdf"]["algorithm"] == "PBKDF2-HMAC-SHA256"
    assert enc_export["kdf"]["iterations"] == 600_000
    assert "salt" in enc_export
    assert "nonce" in enc_export
    assert "ciphertext" in enc_export

    # Decrypt with correct passphrase
    decrypted = cm.decrypt_conversation_export(enc_export, passphrase)
    assert "error" not in decrypted
    assert decrypted["conversation"]["title"] == "Terminal Test"
    assert len(decrypted["messages"]) == 2

    # Verify backwards compatibility: legacy export with 100,000 iterations
    legacy_export = await cm.export_conversation_encrypted(
        conv["id"], passphrase, iterations=100_000
    )
    legacy_decrypted = cm.decrypt_conversation_export(legacy_export, passphrase)
    assert "error" not in legacy_decrypted
    assert legacy_decrypted["conversation"]["title"] == "Terminal Test"

    # Decrypt with incorrect passphrase must fail
    bad_decrypt = cm.decrypt_conversation_export(enc_export, "wrong_passphrase_here")
    assert "error" in bad_decrypt

    # Verify iteration upper and lower bounds protection against DoS
    high_iter_export = dict(enc_export)
    high_iter_export["kdf"] = {"algorithm": "PBKDF2-HMAC-SHA256", "iterations": 5_000_000}
    high_res = cm.decrypt_conversation_export(high_iter_export, passphrase)
    assert "Security refusal" in high_res.get("error", "")

    low_iter_export = dict(enc_export)
    low_iter_export["kdf"] = {"algorithm": "PBKDF2-HMAC-SHA256", "iterations": 500}
    low_res = cm.decrypt_conversation_export(low_iter_export, passphrase)
    assert "Security refusal" in low_res.get("error", "")


@pytest.mark.asyncio
async def test_audit_manager_append_only(temp_db: DatabaseManager):
    """Verify immutable audit log recording."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    am = AuditManager(temp_db)

    await am.log_audit("T0", "status_probe", "completed", "Checked CPU stats")
    await am.log_audit("T2", "file_edit", "pending", "Modifying config file")

    logs = await am.get_audit_logs()
    assert len(logs) == 2
    assert logs[0]["tier"] == "T2"  # Descending order by timestamp
    assert logs[1]["tier"] == "T0"


@pytest.mark.asyncio
async def test_settings_store(temp_db: DatabaseManager):
    """Verify key-value persistent settings storage."""
    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    ss = SettingsStore(temp_db)

    await ss.set("theme", "cyberpunk_dark")
    assert await ss.get("theme") == "cyberpunk_dark"
    assert await ss.get("missing", default="fallback") == "fallback"


@pytest.mark.asyncio
async def test_hybrid_search_and_embedding_cache(temp_db: DatabaseManager):
    """Verify hybrid retrieval invokes embedding fetch and caches query vector in memory."""
    from unittest.mock import AsyncMock, patch

    import httpx

    runner = MigrationRunner(temp_db)
    await runner.run_migrations()
    mem = MemoryManager(temp_db)

    await mem.create_memory("Cyberpunk HUD with neon blue highlights", category="ui")
    await mem.create_memory("Python 3.11 asynchronous fast chat pipeline", category="dev")

    fake_vector = [0.12, 0.45, 0.78, 0.91]
    mock_response = httpx.Response(
        status_code=200,
        json={"embedding": fake_vector},
        request=httpx.Request("POST", "http://127.0.0.1:11434/api/embeddings"),
    )

    query = "cyberpunk UI design"
    assert query not in mem._embedding_cache

    with patch.object(httpx.AsyncClient, "post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        # First call: hits Ollama embedding endpoint and populates cache
        res1 = await mem.search_memories_hybrid(query=query, limit=2)
        assert len(res1) >= 1
        assert mock_post.await_count == 1
        assert query in mem._embedding_cache
        assert mem._embedding_cache[query] == fake_vector

        # Second call with identical query: uses cached vector without calling Ollama again
        res2 = await mem.search_memories_hybrid(query=query, limit=2)
        assert len(res2) >= 1
        assert mock_post.await_count == 1  # Unchanged! Cached.
