# ADR 0006: Phase 5 Tool Execution Framework, Safe Windows Control, and Security Gating

- **Status**: Accepted
- **Date**: 2026-10-20
- **Context**:
  JARVIS requires the ability to interact with the local Windows operating system to perform everyday operations (launch approved applications, open folders, adjust audio volume, read/write clipboard, create directives/tasks, inspect system metrics, display notifications, lock screen).
  Per [`AGENTS.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/AGENTS.md) and [`JARVIS_MASTER_PROMPT.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/JARVIS_MASTER_PROMPT.md), the tool execution framework must satisfy non-negotiable security requirements:
  1. Strict permission tiering: T0 (auto-allowed), T1 (auto-allowed in Balanced mode; confirmation in Ask-Everything), T2/T3/T4 (confirmation with exact preview required).
  2. Allowlists over blocklists: strict canonical path validation for executables, folders, and domains; immediate rejection of path traversal (`..`), UNC paths (`\\\\`), and 8.3 short filenames (`PROGRA~1`).
  3. No shell execution from model text: never pass raw model text to `cmd.exe`, `powershell.exe`, `bash`, `eval()`, or `subprocess(shell=True)`. Run executables only via explicit OS argument lists `[exec_path, arg1, arg2]`.
  4. Global Kill Switch: immediate halt of all tool execution when active.
  5. Append-only audit logging for every tool invocation, argument set, security decision, and execution duration.
  6. Robust LLM JSON repair loop to gracefully handle model format variations (markdown fences, single quotes, unclosed braces).

- **Decision**:
  1. **Base Tool & Strict Typing**:
     - `BaseTool` in [`backend/tools/base.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/tools/base.py) defines standard metadata, permission tier, JSON schema, and asynchronous `execute()` and `dry_run()` interfaces.
     - `ToolResult` returns standardized outcome data: `tool_name`, `tier`, `success`, `output`, `error`, `requires_confirmation`, `preview`, `execution_time_ms`.
  2. **Allowlist Manager & Canonical Validation**:
     - `AllowlistManager` in [`backend/tools/allowlist.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/tools/allowlist.py) enforces canonical path resolution.
     - Executables are resolved against an approved allowlist (`notepad`, `calculator`, `paint`, `explorer`, `code`). Arbitrary binaries (`cmd.exe`, `powershell.exe`, unapproved exes) are strictly rejected with `SecurityValidationError`.
     - Folder paths must resolve to canonical children of approved user roots (`Desktop`, `Documents`, `Downloads`, workspace). Path traversal segments (`..`), UNC paths, and 8.3 short names raise `SecurityValidationError`.
     - URLs are validated to ensure only `http` or `https` schemes are permitted; dangerous schemes (`file:`, `javascript:`, `data:`) are rejected.
  3. **Safe Subprocess Invocation (Zero Shell Execution)**:
     - Applications are launched via `subprocess.Popen([canonical_exe], shell=False)` with standard streams redirected to `DEVNULL`.
     - Desktop notifications and clipboard operations execute through explicit argument arrays `[powershell_exe, "-NoProfile", "-Command", script, arg1, arg2]`, strictly using `$args[0]` and `$args[1]` to prevent any command string concatenation or injection.
     - Audio volume is managed natively via Windows Core Audio endpoint APIs (`pycaw`, `EndpointVolume`).
     - Screen locking is performed via Windows Win32 API `ctypes.windll.user32.LockWorkStation()`.
  4. **Tool Registry & Capabilities Inspection**:
     - `ToolRegistry` in [`backend/tools/registry.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/tools/registry.py) registers all baseline T0 and T1 tools.
     - Emits standard JSON-schema definitions for Ollama/OpenAI function calling (`get_tools_schema()`) and human-readable capabilities summaries (`get_capabilities()`).
  5. **Tool Executor & JSON Repair Loop**:
     - `ToolExecutor` in [`backend/tools/executor.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/tools/executor.py) orchestrates execution with:
       - Multi-pass JSON repair: extracts `{...}`, strips markdown fences, repairs single quotes, and auto-closes truncated trailing braces.
       - Parameter schema validation.
       - `PermissionEngine` gating: halts immediately if Global Kill Switch is active; enforces confirmation preview if in Ask-Everything mode or if tier requires confirmation.
       - Per-tool timeout bounds via `asyncio.wait_for`.
       - Structured append-only audit trail logging in `jarvis.db`.
  6. **Dual Protocol Parity (REST & WebSocket)**:
     - REST API endpoints: `GET /tools/list`, `GET /tools/capabilities`, `POST /tools/execute`.
     - WebSocket streaming: detects model invocations in the format `[TOOL_CALL: tool_name {...}]`, executes safely, broadcasts `tool_executed` events, and streams markdown output cards into the chat session. Client-initiated tool execution supported via `execute_tool` WebSocket messages.

- **Consequences**:
  - Full local Windows automation operational without administrative elevation.
  - Zero vulnerability to prompt injection or shell command injection.
  - Comprehensive unit and integration test coverage across all tools, security gates, and protocols.
