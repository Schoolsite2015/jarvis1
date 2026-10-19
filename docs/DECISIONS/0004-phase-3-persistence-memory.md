# ADR 0004: Phase 3 Persistent Storage, Long-Term Memory, and Task Management

- **Status**: Accepted
- **Date**: 2026-10-19
- **Context**:
  JARVIS requires persistent storage for conversation history, long-term user preferences/memories, directives/tasks, append-only security audit trails, and application settings. The solution must run strictly locally without external cloud databases, support fast full-text search with zero network dependencies, never block the asynchronous event loop during disk I/O, guarantee sensitive data refusal before persistence, and provide instantaneous, explainable context recall and emergency wipe mechanisms.
- **Decision**:
  1. **SQLite 3 with WAL Mode**:
     - Standard embedded SQLite database (`data/jarvis.db`) configured with `PRAGMA journal_mode = WAL;`, `PRAGMA busy_timeout = 5000;`, `PRAGMA foreign_keys = ON;`, and `PRAGMA synchronous = NORMAL;`.
     - Non-blocking asynchronous query execution via `asyncio.to_thread` thread pool.
     - Versioned migration engine (`backend/storage/migrations.py`) tracking schema revisions in `schema_migrations`.
  2. **Full-Text Search with Okapi BM25 (FTS5)**:
     - Long-term memories indexed in SQLite's native `memories_fts` virtual table using FTS5 with automated insert/update/delete synchronization triggers.
     - Context queries score relevancy using BM25 (`ORDER BY bm25(memories_fts)`).
     - Relevant retrieved memories are injected into LLM context via `ContextBuilder` and announced to the frontend via `memory_used` WebSocket events for complete explainability.
  3. **Strict Sensitive Data Refusal Guard**:
     - Any attempt to store passwords, API keys, JWTs, credit card numbers, national identification numbers (SSN, Aadhaar), or OTPs in long-term memory is intercepted by `check_sensitive_data` and rejected with `SensitiveDataRefusalError` (HTTP 400).
  4. **Emergency Purge ("Forget Everything")**:
     - Full memory wipe via `forget_all_memories()` clears `memories`, drops virtual table content, and rebuilds the FTS5 index, logged as a `T4` security audit event.
  5. **Snapshot Backups**:
     - Non-locking point-in-time database snapshot created via SQLite's native online backup API (`con.backup()`), serialized to `data/backups/jarvis_backup_*.db`.
  6. **HUD HUD Directives & Settings UI**:
     - `TasksPanel` provides live directive tracking (add, toggle pending/completed, delete, priority badge: LOW/MED/HIGH).
     - `SettingsDrawer` provides memory inspection, manual preference entry, snapshot backup creation, and a red confirmation-gated emergency wipe button.
- **Consequences**:
  - Full relational and full-text search capabilities with zero extra server processes, external microservices, or paid vector DB services.
  - 100% adherence to Local-First and Privacy principles.
  - Comprehensive test coverage across storage, migrations, FTS5 search, sensitive data rejection, and UI integration.
