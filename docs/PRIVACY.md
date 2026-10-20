# JARVIS Privacy & Data Retention Policy

## 1. Local-First Tenet
JARVIS operates strictly on the user's local machine:
- The backend listens solely on loopback interface (`127.0.0.1`).
- Zero telemetry, usage analytics, or external crash reports are collected or transmitted.
- No network requests are initiated without an explicit user-configured external integration.
- All persistent storage resides in local files inside the workspace root (`data/jarvis.db`).

## 2. Storage Architecture & SQLite WAL Mode
All persistent state is stored in an embedded SQLite database configured for high performance, concurrency, and integrity:
- **Journal Mode**: `WAL` (Write-Ahead Logging) allows concurrent reads while writes take place.
- **Busy Timeout**: 5000 ms to prevent lock contention.
- **Foreign Keys**: Enforced on every connection (`PRAGMA foreign_keys = ON;`).
- **Synchronous Mode**: `NORMAL` ensures durability without disk bottlenecking.
- **Asynchronous Execution**: All synchronous SQLite operations execute in a dedicated Python thread pool via `asyncio.to_thread` to guarantee the FastAPI / WebSocket event loop never blocks.

### Core Relational & Virtual Tables:
1. `conversations`: Conversation sessions with metadata and titles.
2. `messages`: Conversation turns with sender, role, text, and millisecond timestamps.
3. `memories`: Long-term user preferences, profile facts, and instructions.
4. `memories_fts`: FTS5 full-text virtual table synchronized via SQLite triggers (`memories_ai`, `memories_ad`, `memories_au`), ranking relevant context using Okapi BM25.
5. `tasks`: Directives, tasks, routines, and reminders with priority, status (`pending`, `completed`, `cancelled`), and risk tiers (`T1`, `T2`).
6. `audit_logs`: Append-only security audit trail recording caller, action, risk tier (`T0`-`T4`), and approval status.
7. `settings`: Key-value application configuration store.

## 3. Sensitive Data Redaction & Refusal Guard
The system enforces automated regex and pattern scrubbing before logging or saving any data into persistent memory:
- **Automated Refusal**: `MemoryManager.create_memory` executes `check_sensitive_data` before inserting. If sensitive content is detected, the operation is rejected immediately with a `SensitiveDataRefusalError` (HTTP 400).
- **Refused Patterns**:
  - Passwords and explicit credentials (`password=...`, `passwd: ...`)
  - API keys and tokens (e.g. OpenAI `sk-...`, AWS `AKIA...`, GitHub `ghp_...`, Generic `bearer ...`)
  - JWT tokens (`eyJ...`)
  - Credit / Debit card numbers (13-19 digits with Luhn-like structure)
  - Government identification numbers (Aadhaar `\d{4}\s?\d{4}\s?\d{4}`, US SSN `\d{3}-\d{2}-\d{4}`)
  - One-Time Passwords (OTPs) and 2FA verification codes
- **Audit Scrubbing**: In audit logs and telemetry, sensitive tokens and payload arguments are redacted to prevent credential leakage.

## 4. Context Explainability & Memory Recall
When a user prompt arrives:
1. `search_memories(user_text, limit=3)` queries `memories_fts` using BM25 ranking.
2. If matches are found, JARVIS injects a dedicated system context block (`ContextBuilder.build_chat_messages`).
3. JARVIS broadcasts a `memory_used` event to the HUD client so the user has full visibility and explainability regarding which memory items influenced the answer.

## 5. Right to Forget & Emergency Purge
The user maintains full sovereignty over all stored data:
- **Individual Memory Deletion**: Individual memories can be deleted via `DELETE /memories/{memory_id}`.
- **Emergency Wipe ("Forget Everything")**:
  - Triggered via `POST /memories/forget-all` or through the Settings Drawer in the HUD.
  - Purges all records from `memories` and deletes the FTS5 virtual table contents (`memories_fts`).
  - Rebuilds and vacuum-cleans the FTS5 index (`INSERT INTO memories_fts(memories_fts) VALUES('rebuild');`).
  - Logs a `T4` security audit entry recording the wipe event.

## 6. Snapshot Backups
- Online, non-locking database backups can be taken at any time via `POST /system/backup` (or the HUD Settings drawer).
- Uses SQLite's native backup API (`con.backup(dest_con)`) writing timestamped snapshot files to `data/backups/jarvis_backup_YYYYMMDD_HHMMSS.db`.

## 7. Cryptographic Hardening (Phase 9.5)
- **Standard AES-256-GCM Encrypted Exports**: All exported conversation archives can be password-protected using standard `cryptography.hazmat.primitives.ciphers.aead.AESGCM` with PBKDF2-HMAC-SHA256 (600,000 iterations). KDF parameters are embedded in the export payload header for guaranteed future decryptability.
- **Secrets Isolation**: Session credentials are stored outside the Git repository in `%LOCALAPPDATA%\JARVIS\secrets\` with user-exclusive filesystem ACLs (`icacls`).
- **Cloud-Sync Isolation**: Runtime data directories (`data/`, `%LOCALAPPDATA%\JARVIS`) must not reside within OneDrive or cloud-synced folders to prevent remote leakage and SQLite WAL locking issues.
