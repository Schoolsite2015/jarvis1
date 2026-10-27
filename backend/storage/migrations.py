"""Versioned schema migration runner for JARVIS SQLite database."""

from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.storage.database import DatabaseManager

logger = get_logger("storage.migrations")

MIGRATIONS: list[tuple[int, str, list[str]]] = [
    (
        1,
        "0001_initial_schema",
        [
            # 1. Conversations & Messages
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                sender TEXT NOT NULL,
                text TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                is_streaming INTEGER NOT NULL DEFAULT 0
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id);",
            # 2. Long-Term Memories & FTS5 Search
            """
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL DEFAULT 'general',
                content TEXT NOT NULL,
                sensitivity TEXT NOT NULL DEFAULT 'low',
                user_approved INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                expires_at TEXT
            );
            """,
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
                id UNINDEXED,
                content,
                category
            );
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_memories_ai AFTER INSERT ON memories BEGIN
                INSERT INTO memories_fts (id, content, category)
                VALUES (new.id, new.content, new.category);
            END;
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_memories_ad AFTER DELETE ON memories BEGIN
                DELETE FROM memories_fts WHERE id = old.id;
            END;
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_memories_au AFTER UPDATE ON memories BEGIN
                DELETE FROM memories_fts WHERE id = old.id;
                INSERT INTO memories_fts (id, content, category)
                VALUES (new.id, new.content, new.category);
            END;
            """,
            # 3. Tasks & Routines
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                priority TEXT NOT NULL DEFAULT 'medium',
                tier TEXT NOT NULL DEFAULT 'T1',
                due_at TEXT,
                reminder_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);",
            # 4. Audit Log Trail
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                tier TEXT NOT NULL,
                action TEXT NOT NULL,
                status TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                caller TEXT NOT NULL DEFAULT 'user',
                timestamp TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_logs(timestamp);",
            # 5. User Settings & State
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
        ],
    ),
    (
        2,
        "0002_knowledge_and_snapshots",
        [
            # Knowledge Base Documents & Chunks
            """
            CREATE TABLE IF NOT EXISTS knowledge_items (
                id TEXT PRIMARY KEY,
                file_path TEXT NOT NULL,
                file_name TEXT NOT NULL,
                file_type TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                chunk_index INTEGER NOT NULL DEFAULT 0,
                content TEXT NOT NULL,
                metadata TEXT,
                indexed_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_knowledge_path ON knowledge_items(file_path);",
            "CREATE INDEX IF NOT EXISTS idx_knowledge_hash ON knowledge_items(file_hash);",
            # Knowledge FTS5 Virtual Table
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                id UNINDEXED,
                file_path UNINDEXED,
                file_name,
                content,
                file_type
            );
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_knowledge_ai AFTER INSERT ON knowledge_items BEGIN
                INSERT INTO knowledge_fts (id, file_path, file_name, content, file_type)
                VALUES (new.id, new.file_path, new.file_name, new.content, new.file_type);
            END;
            """,
            """
            CREATE TRIGGER IF NOT EXISTS trg_knowledge_ad AFTER DELETE ON knowledge_items BEGIN
                DELETE FROM knowledge_fts WHERE id = old.id;
            END;
            """,
            # Safety Snapshots Table
            """
            CREATE TABLE IF NOT EXISTS safety_snapshots (
                id TEXT PRIMARY KEY,
                source_path TEXT NOT NULL,
                snapshot_path TEXT NOT NULL,
                action_type TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                restored_at TEXT
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_snapshot_src ON safety_snapshots(source_path);",
        ],
    ),
    (
        3,
        "0003_web_research_and_monitors",
        [
            # Web Page Monitors Table ("Watch this page for changes")
            """
            CREATE TABLE IF NOT EXISTS page_monitors (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL DEFAULT '',
                last_hash TEXT NOT NULL DEFAULT '',
                last_content_snippet TEXT NOT NULL DEFAULT '',
                check_interval_minutes INTEGER NOT NULL DEFAULT 60,
                last_checked_at TEXT,
                created_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_monitors_url ON page_monitors(url);",
            # Research Sessions Table
            """
            CREATE TABLE IF NOT EXISTS research_sessions (
                id TEXT PRIMARY KEY,
                topic TEXT NOT NULL,
                queries TEXT NOT NULL DEFAULT '[]',
                sources TEXT NOT NULL DEFAULT '[]',
                report_markdown TEXT NOT NULL DEFAULT '',
                report_path TEXT,
                created_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_research_time ON research_sessions(created_at);",
        ],
    ),
    (
        4,
        "0004_agent_executions_and_steps",
        [
            # Agent Executions Table (Top-level goal and state machine)
            """
            CREATE TABLE IF NOT EXISTS agent_executions (
                id TEXT PRIMARY KEY,
                goal TEXT NOT NULL,
                agent_type TEXT NOT NULL DEFAULT 'supervisor',
                status TEXT NOT NULL DEFAULT 'pending',
                current_step_index INTEGER NOT NULL DEFAULT 0,
                total_steps INTEGER NOT NULL DEFAULT 0,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_agent_exec_status ON agent_executions(status);",
            # Agent Steps Table (Discrete verifiable steps)
            """
            CREATE TABLE IF NOT EXISTS agent_steps (
                id TEXT PRIMARY KEY,
                execution_id TEXT NOT NULL REFERENCES agent_executions(id) ON DELETE CASCADE,
                step_index INTEGER NOT NULL,
                title TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                arguments TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'pending',
                result TEXT,
                verification_result TEXT,
                retry_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_agent_steps_exec ON agent_steps(execution_id);",
        ],
    ),
    (
        5,
        "0005_scheduler_and_student_life",
        [
            # 1. Scheduled Jobs Table (reminders, timers, alarms, recurring routines)
            """
            CREATE TABLE IF NOT EXISTS scheduled_jobs (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                job_type TEXT NOT NULL DEFAULT 'reminder',
                schedule_type TEXT NOT NULL DEFAULT 'once',
                schedule_expr TEXT NOT NULL,
                timezone TEXT NOT NULL DEFAULT 'Asia/Kolkata',
                payload TEXT NOT NULL DEFAULT '{}',
                state TEXT NOT NULL DEFAULT 'active',
                follow_up_state TEXT NOT NULL DEFAULT 'none',
                missed_policy TEXT NOT NULL DEFAULT 'fire_on_boot',
                linked_workflow_id TEXT,
                linked_artifact_id TEXT,
                last_fired_at TEXT,
                next_run_at TEXT,
                fire_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_jobs_next_run ON scheduled_jobs(next_run_at, state);",
            "CREATE INDEX IF NOT EXISTS idx_jobs_state ON scheduled_jobs(state);",
            # 2. Job Execution History & Audit Logs
            """
            CREATE TABLE IF NOT EXISTS job_execution_logs (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL REFERENCES scheduled_jobs(id) ON DELETE CASCADE,
                scheduled_time TEXT NOT NULL,
                fired_time TEXT NOT NULL,
                status TEXT NOT NULL,
                output TEXT NOT NULL DEFAULT '',
                delivery_results TEXT NOT NULL DEFAULT '{}'
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_job_logs_job ON job_execution_logs(job_id);",
            "CREATE INDEX IF NOT EXISTS idx_job_logs_time ON job_execution_logs(fired_time);",
            # 3. Student Assignments & Exams Table
            """
            CREATE TABLE IF NOT EXISTS student_assignments (
                id TEXT PRIMARY KEY,
                course TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                item_type TEXT NOT NULL DEFAULT 'assignment',
                due_at TEXT NOT NULL,
                weight_pct REAL DEFAULT 0.0,
                priority TEXT NOT NULL DEFAULT 'medium',
                status TEXT NOT NULL DEFAULT 'pending',
                grade TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_student_due ON student_assignments(due_at);",
            "CREATE INDEX IF NOT EXISTS idx_student_status ON student_assignments(status);",
            # 4. Student Study & Focus Sessions Table
            """
            CREATE TABLE IF NOT EXISTS study_sessions (
                id TEXT PRIMARY KEY,
                course TEXT NOT NULL DEFAULT 'General',
                topic TEXT NOT NULL DEFAULT '',
                target_duration_minutes INTEGER NOT NULL DEFAULT 25,
                actual_duration_seconds INTEGER NOT NULL DEFAULT 0,
                mode TEXT NOT NULL DEFAULT 'pomodoro',
                status TEXT NOT NULL DEFAULT 'in_progress',
                started_at TEXT NOT NULL,
                ended_at TEXT
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_study_time ON study_sessions(started_at);",
            # 5. Briefing Logs Table
            """
            CREATE TABLE IF NOT EXISTS briefing_logs (
                id TEXT PRIMARY KEY,
                briefing_type TEXT NOT NULL,
                date_str TEXT NOT NULL,
                content_markdown TEXT NOT NULL,
                sections_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_briefing_date ON briefing_logs(date_str, briefing_type);",
        ],
    ),
    (
        6,
        "0006_operator_artifacts_and_contacts",
        [
            # 1. Operator Artifact Registry
            """
            CREATE TABLE IF NOT EXISTS operator_artifacts (
                id TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                canonical_path TEXT NOT NULL UNIQUE,
                sha256_hash TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                workflow_id TEXT,
                recipe_name TEXT,
                status TEXT NOT NULL DEFAULT 'active',
                snapshot_path TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                meta_json TEXT NOT NULL DEFAULT '{}'
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_art_status ON operator_artifacts(status);",
            "CREATE INDEX IF NOT EXISTS idx_art_workflow ON operator_artifacts(workflow_id);",
            "CREATE INDEX IF NOT EXISTS idx_art_created ON operator_artifacts(created_at);",
            # 2. Operator Contacts Allowlist (WhatsApp & Communications)
            """
            CREATE TABLE IF NOT EXISTS operator_contacts (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                aliases_json TEXT NOT NULL DEFAULT '[]',
                phone_e164 TEXT NOT NULL UNIQUE,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_contacts_name ON operator_contacts(name);",
            # 3. Trust Grants Table (Turbo+ Scoped Grants)
            """
            CREATE TABLE IF NOT EXISTS trust_grants (
                id TEXT PRIMARY KEY,
                scope_type TEXT NOT NULL,
                scope_target TEXT NOT NULL,
                max_tier TEXT NOT NULL DEFAULT 'T2',
                granted_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                is_revoked INTEGER NOT NULL DEFAULT 0,
                revoked_at TEXT,
                created_by TEXT NOT NULL DEFAULT 'user'
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_grants_active ON trust_grants(is_revoked, expires_at);",
            # 4. Operator Workflow Runs Table
            """
            CREATE TABLE IF NOT EXISTS operator_workflow_runs (
                id TEXT PRIMARY KEY,
                recipe_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'running',
                slots_json TEXT NOT NULL DEFAULT '{}',
                current_step_idx INTEGER NOT NULL DEFAULT 0,
                step_results_json TEXT NOT NULL DEFAULT '[]',
                linked_job_id TEXT,
                linked_artifact_id TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_wf_runs_status ON operator_workflow_runs(status);",
            "CREATE INDEX IF NOT EXISTS idx_wf_runs_recipe ON operator_workflow_runs(recipe_name);",
            # 5. WhatsApp Send Rate Limiting & Audit Log
            """
            CREATE TABLE IF NOT EXISTS whatsapp_usage_log (
                id TEXT PRIMARY KEY,
                recipient TEXT NOT NULL,
                phone_e164 TEXT NOT NULL,
                message_hash TEXT NOT NULL,
                sent_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'sent'
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_wa_log_sent ON whatsapp_usage_log(sent_at);",
        ],
    ),
    (
        7,
        "0007_personal_memory_and_document_catalog",
        [
            "ALTER TABLE memories ADD COLUMN archived_at TEXT;",
            """CREATE TABLE IF NOT EXISTS personal_revisions (
                id TEXT PRIMARY KEY, resource TEXT NOT NULL, resource_id TEXT NOT NULL,
                operation TEXT NOT NULL, before_json TEXT NOT NULL, created_at TEXT NOT NULL
            );""",
            """CREATE TABLE IF NOT EXISTS document_library (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
                source_path TEXT NOT NULL, sha256 TEXT NOT NULL, size_bytes INTEGER NOT NULL,
                media_type TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                archived_at TEXT
            );""",
            "CREATE INDEX IF NOT EXISTS idx_document_category ON document_library(category, archived_at);",
        ],
    ),
    (
        8,
        "0008_selected_document_text_index",
        [
            """CREATE TABLE IF NOT EXISTS library_index (
                document_id TEXT PRIMARY KEY REFERENCES document_library(id) ON DELETE CASCADE,
                source_sha256 TEXT NOT NULL, indexed_at TEXT NOT NULL, method TEXT NOT NULL,
                character_count INTEGER NOT NULL, chunk_count INTEGER NOT NULL
            );""",
            """CREATE TABLE IF NOT EXISTS library_chunks (
                id TEXT PRIMARY KEY, document_id TEXT NOT NULL REFERENCES library_index(document_id) ON DELETE CASCADE,
                ordinal INTEGER NOT NULL, location TEXT NOT NULL, content TEXT NOT NULL
            );""",
            "CREATE INDEX IF NOT EXISTS idx_library_chunks_document ON library_chunks(document_id);",
            "CREATE VIRTUAL TABLE IF NOT EXISTS library_fts USING fts5(id UNINDEXED, content);",
            """CREATE TRIGGER IF NOT EXISTS trg_library_chunk_ai AFTER INSERT ON library_chunks BEGIN
                INSERT INTO library_fts(id,content) VALUES(new.id,new.content);
            END;""",
            """CREATE TRIGGER IF NOT EXISTS trg_library_chunk_ad AFTER DELETE ON library_chunks BEGIN
                DELETE FROM library_fts WHERE id=old.id;
            END;""",
        ],
    ),
    (
        9,
        "0009_local_form_review_sheets",
        [
            """CREATE TABLE IF NOT EXISTS form_reviews (
                id TEXT PRIMARY KEY, source_kind TEXT NOT NULL, source_label TEXT NOT NULL,
                schema_hash TEXT NOT NULL, review_json TEXT NOT NULL,
                mapping_count INTEGER NOT NULL, created_at TEXT NOT NULL
            );""",
        ],
    ),
    (
        10,
        "0010_form_review_lineage",
        [
            "ALTER TABLE form_reviews ADD COLUMN parent_review_id TEXT;",
            "CREATE INDEX IF NOT EXISTS idx_form_review_parent ON form_reviews(parent_review_id);",
        ],
    ),
    (
        11,
        "0011_local_form_handoffs",
        [
            """CREATE TABLE IF NOT EXISTS form_handoffs (
                id TEXT PRIMARY KEY, review_id TEXT NOT NULL, request_hash TEXT NOT NULL,
                status TEXT NOT NULL, snapshot_json TEXT, result_json TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );""",
        ],
    ),
]


class MigrationRunner:
    """Manages tracking and applying versioned SQL migrations."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager

    async def init_migration_table(self) -> None:
        """Create schema_migrations tracker table if not present."""
        sql = """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
        await self.db.execute_query(sql)

    async def get_applied_versions(self) -> set[int]:
        """Return the set of migration versions already applied."""
        rows = await self.db.fetch_all("SELECT version FROM schema_migrations ORDER BY version;")
        return {int(row["version"]) for row in rows}

    async def run_migrations(self) -> list[str]:
        """Apply all pending migrations in sequence."""
        await self.init_migration_table()
        applied = await self.get_applied_versions()
        applied_now: list[str] = []

        for version, name, statements in MIGRATIONS:
            if version in applied:
                continue

            logger.info("Applying migration %04d: %s...", version, name)
            for stmt in statements:
                cleaned = stmt.strip()
                if cleaned:
                    if cleaned.startswith("ALTER TABLE memories ADD COLUMN archived_at"):
                        columns = await self.db.fetch_all("PRAGMA table_info(memories)")
                        if any(column["name"] == "archived_at" for column in columns):
                            continue
                    if cleaned.startswith("ALTER TABLE form_reviews ADD COLUMN parent_review_id"):
                        columns = await self.db.fetch_all("PRAGMA table_info(form_reviews)")
                        if any(column["name"] == "parent_review_id" for column in columns):
                            continue
                    await self.db.execute_query(cleaned)

            now_iso = datetime.now(UTC).isoformat()
            await self.db.execute_query(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?);",
                (version, name, now_iso),
            )
            applied_now.append(f"{version:04d}_{name}")
            logger.info("Migration %04d: %s applied successfully.", version, name)

        return applied_now


def ensure_schema_sync(con: Any) -> None:
    """Synchronously verify and initialize schema tables on first connection."""
    cur = con.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        );
        """
    )
    cur.execute("SELECT version FROM schema_migrations;")
    applied = {int(row[0]) for row in cur.fetchall()}
    for version, name, statements in MIGRATIONS:
        if version in applied:
            continue
        for stmt in statements:
            cleaned = stmt.strip()
            if cleaned:
                if cleaned.startswith("ALTER TABLE memories ADD COLUMN archived_at"):
                    cur.execute("PRAGMA table_info(memories)")
                    if any(column[1] == "archived_at" for column in cur.fetchall()):
                        continue
                if cleaned.startswith("ALTER TABLE form_reviews ADD COLUMN parent_review_id"):
                    cur.execute("PRAGMA table_info(form_reviews)")
                    if any(column[1] == "parent_review_id" for column in cur.fetchall()):
                        continue
                cur.execute(cleaned)
        now_iso = datetime.now(UTC).isoformat()
        cur.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?);",
            (version, name, now_iso),
        )
    con.commit()
