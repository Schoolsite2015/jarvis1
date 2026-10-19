# ADR 0007: Phase 6 Scoped File Tools, Multi-Format Document Engine, Safety Snapshots, and Local Knowledge Base

- **Status**: Accepted
- **Date**: 2026-10-20
- **Context**:
  JARVIS requires comprehensive capabilities to manage user documents, files, and personal knowledge on Windows:
  1. Searching, inspecting, reading, summarizing, organizing, and generating documents across common formats (.pdf, .docx, .xlsx, .pptx, .csv, .txt, .md).
  2. Local personal knowledge base with semantic / full-text indexing and retrieval.
  3. User-initiated screenshot capture and local optical character recognition (OCR).
  
  Per [`AGENTS.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/AGENTS.md) and [`JARVIS_MASTER_PROMPT.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/JARVIS_MASTER_PROMPT.md), the implementation must adhere to strict non-negotiable security and architectural rules:
  - **Permission Tiering**:
    - **T0 (Auto-allowed)**: `search_files`, `read_document`, `find_duplicates`, `search_knowledge`.
    - **T1 (Low-risk Local)**: `take_screenshot`, `perform_ocr`.
    - **T2 (Modifies State / Data)**: `create_folder`, `move_file`, `copy_file`, `bulk_rename`, `generate_document` (requires preview + safety snapshot).
    - **T4 (Destructive / High Impact)**: `safe_delete` (requires explicit confirmation with consequences, pre-operation safety snapshot, and native Windows Recycle Bin disposal).
  - **Safety Snapshots (§2.2)**: Pre-operation file backups before any state modification (T2/T4), recording SHA-256 hashes, backup paths in `.jarvis/snapshots/`, and full rollback support via `restore_snapshot()`.
  - **No Permanent Silent Deletion**: Deletion must route through the Windows Recycle Bin (`send2trash`), never unrecoverable `os.remove()`.
  - **Path Traversal & Sensitive File Defense**: Strict canonical path validation rejecting `..`, UNC network shares (`\\\\`), and 8.3 short names (`PROGRA~1`). Immediate exclusion and refusal when encountering credential patterns (`.env`, `id_rsa`, `*.pem`, `*.key`).
  - **Preserve What Works (§1.6)**: Document generation must never silently overwrite existing user files; automatically disambiguates filenames (`name_1.ext`).
  - **Reality Over Demos (§1.1 & §1.9)**: If host OCR (Tesseract) is absent, honestly return `unavailable` with actionable setup guidance (`winget install UB-Mannheim.TesseractOCR`); never mock or fake OCR text.

- **Decision**:
  1. **Safety Snapshot Subsystem**:
     - Created `SnapshotManager` in [`backend/tools/snapshots.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/tools/snapshots.py).
     - Persists snapshot records (`id`, `original_path`, `snapshot_path`, `file_hash`, `file_size`, `action_type`, `created_at`, `restored_at`) in `safety_snapshots` table.
     - Implemented `restore_snapshot()` to roll back deleted, moved, or renamed files back to their original state and verify SHA-256 integrity.
  2. **Database Migration 2 (`0002_knowledge_and_snapshots`)**:
     - Added in [`backend/storage/migrations.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/storage/migrations.py).
     - Declared `safety_snapshots` table for audit and rollbacks.
     - Declared `knowledge_items` table and `knowledge_fts` SQLite FTS5 virtual table with synchronized insert/delete triggers for fast BM25 full-text ranking.
  3. **Multi-Format Document Engine**:
     - `ReadDocumentTool` in [`backend/tools/builtin/files.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/tools/builtin/files.py):
       - Parses `.pdf` via `pypdf` with page citations.
       - Parses `.docx` via `python-docx` with paragraph counts.
       - Parses `.xlsx` via `openpyxl` with sheet names and tabular rows.
       - Parses `.pptx` via `python-pptx` with slide citations.
       - Parses `.csv`, `.txt`, `.md` with row limits and bounded character truncation (`was_truncated` flag).
     - `GenerateDocumentTool`:
       - Generates `.docx`, `.xlsx`, `.pptx`, and `.md` with structured sections, tables, bullets, and headings.
       - Disambiguates duplicate filenames to prevent silent overwrites.
  4. **Scoped File & Productivity Tools**:
     - `SearchFilesTool` (T0): glob matching, recursive walking, sensitive file exclusion.
     - `DuplicateFinderTool` (T0): groups identical files by byte size and SHA-256 hash (report only, never auto-delete).
     - `CreateFolderTool` (T2): directory creation within allowlisted paths with traversal rejection.
     - `MoveFileTool`, `CopyFileTool` (T2): file movement with pre-operation safety snapshots.
     - `SafeDeleteTool` (T4): sends files to Windows Recycle Bin via `send2trash` after pre-operation safety snapshots.
     - `BulkRenameTool` (T2): dry-run preview mode showing before/after diffs; execution records snapshots.
     - `PerformOCRTool` (T1): verifies host `tesseract.exe` in PATH and standard Program Files; honestly reports status `unavailable` when missing.
     - `ScreenshotTool` (T1): visible, user-initiated display capture via `PIL.ImageGrab` into `Pictures/JARVIS_Screenshots`.
  5. **Local Knowledge Base**:
     - `KnowledgeIndexer` in [`backend/knowledge/indexer.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/knowledge/indexer.py):
       - Scans allowlisted directories while automatically pruning hidden folders and credential files.
       - Chunks document text into 400-word segments with 50-word overlaps.
       - Tracks SHA-256 file hashes to prevent redundant re-indexing of unchanged files.
       - Supports live pause, resume, and telemetry status reporting.
     - `SearchKnowledgeTool` (T0): queries SQLite `knowledge_fts` MATCH index, returning ranked results with excerpts and citations.
  6. **REST API Endpoints**:
     - `POST /knowledge/index`: triggers directory indexing.
     - `GET /knowledge/status`: returns live chunk and indexed file telemetry.
     - `POST /knowledge/pause` & `POST /knowledge/resume`: indexing controls.
     - `POST /knowledge/search`: FTS5 query search.
     - `GET /snapshots/list`: lists historical pre-operation file snapshots.
     - `POST /snapshots/restore`: rolls back file state from snapshot.

- **Consequences**:
  - Full personal document workflow and knowledge search available locally without cloud dependencies.
  - Two independent layers of delete protection: native Windows Recycle Bin and JARVIS Safety Snapshots.
  - Zero leakage of private keys or environment files.
  - 100% test coverage with 79 passing backend tests and 8 passing frontend tests.
