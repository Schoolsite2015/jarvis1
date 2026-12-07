# JARVIS — Personal AI Operating Assistant for Windows

JARVIS is a local-first, privacy-respecting, modular personal AI operating assistant for Windows PC, designed for real daily productivity, safe system control, and speech interaction.

---

## Windows desktop launch

The current local desktop build has a **JARVIS** shortcut on the Windows desktop and an executable at `%LOCALAPPDATA%\JARVIS\application\JARVIS.exe`. It starts the backend and production dashboard automatically in a native WebView2 window. The repository fallback is **Launch JARVIS.vbs**.

Try **“What's happening on my computer?”**, **“Open calculator”**, or **“Remind me in 5 minutes to take a break”**. Tap the microphone to record, then tap it again to transcribe and send. Microphone capture is opt-in; no wake-word recording starts automatically. Use the system tray to hide the dashboard while reminders run; closing the window quits the app.

Sign-in startup remains off until explicitly enabled and approved under **Settings → Advanced → Windows desktop**. Emergency stop is available in the UI; the registered Windows-wide hotkey is **Ctrl+Alt+Shift+K** (the UI-local shortcut remains Ctrl+Shift+K).

The operator reliability milestone adds **ACTIVITY → Operator Workflows → Windows applications**, an authenticated refreshable application index, duplicate-task protection, step checkpoints, and verified GUI text saving. See [operator repair, evidence, and remaining scope](docs/OPERATOR_RELIABILITY_M1.md).

**MEMORY & FILES → Memory Center** manages selected non-sensitive facts, corrections, expiry, reversible archives, and explicitly selected document references with hash verification. Changes use the confirmation broker. The private credential vault is unavailable. See [memory milestone 2, verification, and limits](docs/PERSONAL_MEMORY_M2.md).

Selected TXT, PDF text layers, and DOCX files can now be extracted into local text search through a **separate indexing approval**. Results include source locations and hashes; changed/missing/archived sources are excluded. OCR and document question-answering remain unavailable. See [document ingestion milestone 3 and evidence](docs/DOCUMENT_INGESTION_M3.md).

**MEMORY & FILES → Form Review** inspects one isolated-browser form or pasted schema, proposes non-sensitive values from saved facts and cited document quotes, and saves a local review sheet after exact approval. The source form stays unchanged; filling, attachments and submission are unavailable. See [form review milestone 4 and evidence](docs/FORM_REVIEW_M4.md).

Saved sheets support **Revise this sheet**: load the historical schema, reselect stale sources, review added/changed/removed values, and approve a linked new version. The original remains intact, and version links survive restart. See [review corrections milestone 5](docs/FORM_REVISIONS_M5.md).

**Local sandbox handoff** matches a saved sheet to a freshly inspected local form and, after exact approval, fills and verifies a separate static browser copy. JavaScript, browser network and submission are blocked; the source tab stays unchanged. This is a local rehearsal, with snapshots, stop and replay protection. See [handoff milestone 6](docs/FORM_HANDOFF_M6.md).

Settings also provides live backend diagnostics, real SQLite snapshots, installed model discovery, and CPU benchmark results saved in local AppData. See [diagnostics verification and limits](docs/DIAGNOSTICS_DELIVERY.md) for the measured behavior and remaining robotics test failures.

The native window starts maximized to keep the composer visible across monitors. Window inventory runs separately from the chat event loop; see [native startup verification](docs/DESKTOP_STARTUP_DELIVERY.md).

Model selections save to local SQLite and restore after a full restart. A missing saved model is reported unavailable until you choose an installed replacement. See [model preference verification](docs/MODEL_PREFERENCES_DELIVERY.md).

The Android text-chat pilot is installed and paired on the user's CMF Phone 1 (Android 16). Real phone-to-desktop clock and local AI replies were verified. Keep Windows JARVIS and the authorized ADB loopback tunnel running; phone voice, calls and standalone network access are not implemented. See [Android companion build, verification, and limitations](docs/ANDROID_COMPANION_DELIVERY.md).

To rebuild locally, run `scripts\build-desktop.ps1`, then `scripts\package-desktop.ps1`. Install `backend\requirements-desktop.txt` and `backend\requirements-packaging.txt` in `.venv` when setting up another checkout. This executable is a local launcher backed by the checkout and its Python environment; it is not a self-contained signed installer. See [desktop delivery and verification](docs/DESKTOP_DELIVERY.md) for precise status and limitations.

---

## 1. Prerequisites & Hardware Reality

### Verified System Requirements
- **OS**: Windows 10/11 64-bit (Windows 11 Pro tested)
- **CPU**: Modern multi-core CPU (Intel Core i5-12400F 6C/12T tested)
- **RAM**: 16 GB minimum
- **Inference Profile**: CPU-only execution. All local LLMs run quantized (3B–8B parameter class) on CPU.
- **Software Dependencies**:
  - Python 3.11+ (`py -3.11` recommended)
  - Node.js LTS (v20+ or v24+) & npm
  - Git
  - Ollama (installed locally at `127.0.0.1:11434`)

If any dependency is missing, install using Windows Package Manager (`winget`):
```powershell
winget install Python.Python.3.11
winget install OpenJS.NodeJS.LTS
winget install Git.Git
winget install Ollama.Ollama
```

---

## 2. Quickstart (One-Command Setup)

Run the automated setup script from PowerShell:
```powershell
.\scripts\setup.ps1
```
This script automatically:
1. Verifies all software prerequisites (Python, Node, Git, Ollama).
2. Creates the Python 3.11 virtual environment (`.venv`).
3. Installs backend dependencies (FastAPI, Pydantic v2, Uvicorn, Pytest, Ruff, Mypy).
4. Installs frontend dependencies (React 18, Vite 6, TypeScript, Vitest).
5. Creates a default `.env` configuration file from `.env.example`.

---

## 3. Running JARVIS

Start both the backend Core API and frontend HUD with a single command:
```powershell
.\scripts\dev.ps1
```
- **Backend API**: [http://127.0.0.1:8000](http://127.0.0.1:8000) (Interactive Swagger Docs at [/docs](http://127.0.0.1:8000/docs) with Bearer Auth)
- **Health Check**: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) (Public minimal probe: `{"status":"ok"}`)
- **System Status**: [http://127.0.0.1:8000/status](http://127.0.0.1:8000/status) (Requires `Authorization: Bearer <token>`)
- **WebSocket Channel**: `ws://127.0.0.1:8000/ws` (Requires `jarvis-auth.<token>` subprotocol or initial `auth` message; query string tokens are rejected)
- **Frontend HUD**: [http://127.0.0.1:5173](http://127.0.0.1:5173)

### HUD Hotkeys & Navigation
- `Ctrl+Shift+K`: Toggle Emergency Kill Switch immediately
- `Enter`: Transmit command / prompt in chat console
- Microphone: Click to start recording, then click again to transcribe and send; the workspace shows the actual assistant state.

---

## 4. Running Tests & Diagnostics

### Run All Tests & Linters
```powershell
.\scripts\test.ps1
```
This runs:
1. Python linting (`ruff check backend`)
2. Python type checking (`mypy backend`)
3. Backend unit and integration test suite (`pytest`)
4. Frontend TypeScript build validation (`npm run build`)
5. Frontend unit test suite (`vitest run`)

### Run Hardware & Environment Diagnostics
```powershell
.\scripts\diagnose.ps1
```

---

## 5. Security & Permission Model

JARVIS follows a zero-compromise security model:
- **T0 (Read-Only)**: Harmless reads (time, system stats) auto-allowed.
- **T1 (Low-Risk Local)**: Local actions on allowlists (volume, open app) auto-allowed if enabled.
- **T2 (Modifies State)**: File creation/editing requires UI preview and confirmation.
- **T3 (External Side Effects)**: Outbound communication (email, calls) **always** requires explicit confirmation.
- **T4 (Destructive)**: File deletion / process termination requires confirmation with rollback snapshots.
- **FORBIDDEN**: Credential extraction, stealth recording, or auth bypass is permanently blocked.
- **Global Kill Switch**: Halts all automation immediately.

See [docs/PERMISSIONS.md](docs/PERMISSIONS.md), [docs/OPERATOR.md](docs/OPERATOR.md), and [AGENTS.md](AGENTS.md) for full specifications.

---

## 6. Desktop Operator Workflows (Phase 10B)
Natural-language control over local Windows applications and tasks using English and Hinglish directives:
- **Declarative Recipes**: 8 JSON recipes (`whatsapp_send`, `notepad_write_save`, `create_file`, `window_control`, `open_app`, `reminder_follow_up_delete`, `find_and_open_file`, `screenshot_to_folder`).
- **Turbo+ Scoped Trust Grants**: Time-limited grants scoped to specific directories or applications (capped at T2).
- **WhatsApp Integration**: URI-based dispatch, contact allowlist, strict rate limits (10/hr, 40/day), and non-bypassable T3 confirmation.
- **Temporary File Lifecycle**: "Check later, then ask before deleting" lifecycle with T4 confirmation and safe Recycle Bin deletion via `send2trash`.
- **Security Blocklist**: Hardcoded refusal to interact with password managers, UAC dialogs, or secret/PIN inputs.

---

## 7. Contributing, Security & License

- **Contributing**: See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) for development setup, verification checks, and architectural guidelines.
- **Security**: See [SECURITY.md](SECURITY.md) for the security model and vulnerability reporting instructions.
- **License**: Released under the [MIT License](LICENSE).


