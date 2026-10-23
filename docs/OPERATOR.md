# Desktop Operator: Natural-Language Control of Windows PC (Phase 10B)

The **Desktop Operator** subsystem gives JARVIS natural-language control over local Windows applications and tasks using English and Hinglish directives (e.g. *"Open Notepad and write Kal test hai, save as notes.txt on Desktop and remind me to check it in 10 minutes"* or *"WhatsApp Rahul ko message bhejo ki class cancel ho gayi"*).

The subsystem is built strictly around declarative workflow recipes, independent post-execution verification, scoped trust grants, and the non-negotiable security tiers defined in [`AGENTS.md`](../AGENTS.md).

---

## 1. Architectural Overview

```
                                [ User Command / Directive ]
                               (English / Hinglish / STT Voice)
                                              │
                                              ▼
                             ┌─────────────────────────────────┐
                             │    Slot & Intent Extractor      │
                             │  (backend/operator/slots.py)    │
                             └────────────────┬────────────────┘
                                              │
                                              ▼
                               ┌─────────────────────────────┐
                               │       Operator Engine       │
                               │ (backend/operator/engine.py)│
                               └──────┬──────────────────────┘
                                      │
            ┌─────────────────────────┼─────────────────────────┐
            ▼                         ▼                         ▼
   ┌─────────────────┐       ┌─────────────────┐       ┌─────────────────┐
   │ Recipe Registry │       │ Turbo+ Grants   │       │ Confirmation    │
   │  (8 Declarative │       │ (Time-Limited,  │       │     Broker      │
   │    JSON files)  │       │  Folder / App)  │       │ (T3/T4 Enforced)│
   └────────┬────────┘       └────────┬────────┘       └────────┬────────┘
            │                         │                         │
            └─────────────────────────┼─────────────────────────┘
                                      │
                                      ▼
                      ┌───────────────────────────────┐
                      │        Native Adapters        │
                      │  - Notepad (UIA / Direct)     │
                      │  - WhatsApp (URI / Limiter)   │
                      │  - Window Manager (Win32)     │
                      │  - Security Blocklist         │
                      └───────────────┬───────────────┘
                                      │
                                      ▼
                      ┌───────────────────────────────┐
                      │    Independent Verification   │
                      │ (Disk check, SHA-256, Status) │
                      └───────────────┬───────────────┘
                                      │
                                      ▼
                      ┌───────────────────────────────┐
                      │   Artifact & Run Persistence  │
                      │   (SQLite 0006 Tables & HUD)  │
                      └───────────────────────────────┘
```

---

## 2. Declarative Workflow Recipes

Workflows are defined as declarative JSON schemas under `backend/operator/recipes/`. Each recipe defines:
- **`name` & `description`**: Identification and description.
- **`required_slots`**: Mandatory parameters extracted by `slots.py`.
- **`steps`**: Ordered sequence of tool calls with slot parameter mappings.
- **`verification`**: Explicit post-step checks (e.g., verifying file existence on disk, matching text contents, verifying window states).

### The 12 Declarative Recipes

| Recipe Name | Description | Key Slots | Tools / Verification |
|---|---|---|---|
| `whatsapp_send` | Resolves contact, enforces limits, prepares URI, and opens WhatsApp | `contact`, `message` | `operator_resolve_contact`, `operator_whatsapp_prefill`, `operator_whatsapp_send` |
| `create_file` | Direct-writes file to allowlisted directory | `file_name`, `folder`, `content` | `operator_create_file` (Disk & hash verification) |
| `notepad_write_save` | Launches Notepad, types text, and saves file | `file_name`, `folder`, `content` | `operator_launch_notepad`, `operator_notepad_type`, `operator_notepad_save_as` |
| `open_app` | Launches an allowlisted application | `app` | `operator_launch_app` (Checks running process) |
| `window_control` | Controls active window state / closing | `window_action`, `app` | `operator_window_action` (Checks unsaved changes for close) |
| `reminder_follow_up_delete` | Creates temporary file, schedules reminder, enters review state | `file_name`, `folder`, `content`, `time_expr` | `operator_create_file` + `operator_schedule_reminder` |
| `find_and_open_file` | Locates file in common folders and opens it | `file_name` | `operator_find_and_open_file` (Path existence) |
| `screenshot_to_folder` | Captures desktop screenshot and saves to specified folder | `folder` | `operator_capture_screenshot` (File verification) |
| `open_browser_url` | Opens an allowlisted URL in an approved browser using argument vectors | `url`, `app` | `operator_open_browser_url` (Process launched check) |
| `web_search` | Queries an allowlisted search engine (Google/DuckDuckGo/Bing) via argument vectors | `content`, `app` | `operator_web_search` (Process launched check) |
| `jarvis_browser_youtube` | Searches YouTube and plays video in visible headed Chromium with isolated profile | `content` | `operator_jarvis_browser_youtube` (Safety checks: login/captcha/payment) |
| `system_volume` | Inspects or sets master endpoint audio volume (0-100) or mute/unmute | `content` | `operator_system_volume` (Endpoint volume check) |

---

## 3. Natural-Language Slot & Intent Extractor

`backend/operator/slots.py` parses complex natural-language directives into structured `ExtractedSlots` across both English and Hinglish syntax:

### Supported Command Patterns
1. **WhatsApp Directives**:
   - English: `"Send WhatsApp message to Rahul saying I am on my way"`
   - Hinglish: `"WhatsApp pe Priya ko bolo class 3 baje shuru hogi"`
   - Hinglish: `"Rahul ko whatsapp message bhejo kal meeting hai"`
2. **Notepad & Text File Writing**:
   - English: `"Open Notepad, write Meeting Summary, save it as summary.txt on Desktop"`
   - Hinglish: `"Notepad kholo, usme likho Kal lab test hai, aur Desktop pe notes.txt save karo"`
   - Hinglish: `"Desktop pe test.txt banao jisme likho Hello World"`
3. **Check Later & Follow-Up Lifecycle**:
   - English: `"Create notes.txt on Desktop with content Review math chapter, and remind me to check it in 15 minutes"`
   - Hinglish: `"Desktop pe reminder.txt banao aur 10 minute baad remind karo dekhne ke liye"`
4. **Window Management & App Launch**:
   - English: `"Snap Notepad to the left half of the screen"`
   - English: `"Minimize the active window"`
   - Hinglish: `"Notepad ko left side snap karo"`
   - Hinglish: `"Chrome open karo"`

### Ambiguity Handling
When required slots are absent from a user command (e.g. *"Send a WhatsApp message"* without contact or text), the extractor populates `missing_slots` and produces a natural clarification prompt (e.g. *"Who would you like to message on WhatsApp?"*).

---

## 4. Permission Model & Turbo+ Scoped Trust Grants

The Operator strictly adheres to the Permission Tiers defined in `AGENTS.md`:

```
   ┌────────────────────────────────────────────────────────┐
   │ T0 / T1: Read-only / Low-risk Local                    │  --> Auto-allowed
   ├────────────────────────────────────────────────────────┤
   │ T2: Modifies State / Files                             │  --> Auto-allowed ONLY under valid
   │                                                        │      Turbo+ Scoped Trust Grant;
   │                                                        │      Otherwise requires Broker Approval
   ├────────────────────────────────────────────────────────┤
   │ T3: External Side-Effects (WhatsApp Sends)             │  --> ALWAYS REQUIRES BROKER CONFIRMATION
   │ T4: Destructive / High Impact (Recycle Bin Deletion)   │  --> CANNOT BE BYPASSED BY TRUST GRANTS!
   └────────────────────────────────────────────────────────┘
```

### Turbo+ Scoped Trust Grants
- Users can create scoped trust grants via the HUD or REST API (`POST /operator/grants`).
- **Scope Target**: Strictly limited to a canonical directory (e.g. `C:\Users\pc\Desktop`) or an allowlisted executable.
- **Time Limitation**: Each grant specifies an exact expiration timestamp (default 1 to 2 hours, maximum 8 hours).
- **Hard Tier Cap**: Max permitted tier is **T2**. A trust grant **cannot** grant T3 or T4 privileges under any circumstances.
- **Revocability**: Instant revocation at any time via `POST /operator/grants/{id}/revoke`.

---

## 5. WhatsApp Desktop App Integration

To maintain 100% honesty and zero fake capabilities, JARVIS integrates with the official Windows WhatsApp Desktop application via protocol URIs and UI Automation:

1. **Protocol URI**: Builds `whatsapp://send?phone=<e164>&text=<encoded_text>`.
2. **Contact Allowlist**: Contact names and aliases are resolved exclusively through `operator_contacts`. Unknown recipients are blocked.
3. **Hard Rate Limiting**:
   - Maximum **10 messages per hour**.
   - Maximum **40 messages per day**.
   - Mandatory **10-second cooldown** between consecutive sends.
   - Enforced by `backend/storage/operator.py` via `whatsapp_usage_log`.
4. **Non-Bypassable T3 Confirmation**: Every WhatsApp dispatch requires explicit human confirmation showing recipient, phone number, and message preview.
5. **Self-Chat Verification Script**:
   Execute `scripts\verify-whatsapp.ps1` to verify WhatsApp integration against your own phone number without sending external messages.

---

## 6. Temporary File Lifecycle ("Check Later, Then Ask Before Deleting")

For temporary documents, scratchpads, and study notes:
1. **Creation**: JARVIS creates the file on Desktop or Documents and registers it in `operator_artifacts` (`status = 'active'`).
2. **Scheduling**: A follow-up reminder is automatically created in `scheduler_engine` for the requested duration.
3. **Review State**: The workflow enters `status = 'waiting_user'`.
4. **User Done Signal**: When the user clicks **"Mark Review Done"** in the HUD or sends `operator_follow_up`:
   - JARVIS triggers `handle_user_done_and_request_delete(run_id)`.
   - The file is marked `status = 'pending_delete'`.
   - A **T4 confirmation request** is submitted to `confirmation_broker` with clear warning: *"Move file to Windows Recycle Bin with rollback snapshot"*.
5. **Safe Recycle Bin Deletion**:
   - Upon human approval, a rollback snapshot is captured in `.jarvis/snapshots/`.
   - The file is safely moved to the Windows Recycle Bin using `send2trash`.
   - The artifact state is updated to `'deleted'`.

---

## 7. Security Blocklist & Target Protection

`backend/operator/adapters/secure_blocklist.py` intercepts all automation attempts and strictly blocks interactions with sensitive targets:

### Blocked Applications & Windows
- **Password Managers**: Bitwarden, 1Password, KeePass, LastPass, Dashlane.
- **System Elevation & Credentials**: User Account Control (`consent.exe`), Windows Security, Credential Manager, Windows Defender.
- **Terminal Elevation**: Windows Terminal running as Administrator.

### Blocked UI Elements
- Controls whose `control_type`, `name`, or `automation_id` contains `password`, `pin`, `otp`, or `secret`.

Attempts to interact with blocked windows or controls immediately abort the workflow and log a security violation.

---

## 8. REST & WebSocket API Reference

All endpoints require `Authorization: Bearer <session_token>`.

### REST Endpoints
- `POST /operator/command`: Dispatch an English/Hinglish operator prompt.
- `POST /operator/follow-up/done`: Signal review completed for a temporary artifact workflow.
- `GET /operator/recipes`: List all 8 declarative recipes.
- `GET /operator/workflows`: List recent workflow execution runs and their states.
- `GET /operator/workflows/{id}`: Inspect specific workflow run details and verification results.
- `GET /operator/grants`: List active and historical trust grants.
- `POST /operator/grants`: Create a new scoped Turbo+ trust grant (`scope_type`, `scope_target`, `duration_hours`).
- `POST /operator/grants/{id}/revoke`: Immediately revoke an active trust grant.
- `GET /operator/contacts`: List allowlisted WhatsApp contacts.
- `POST /operator/contacts`: Add a new allowlisted contact (`name`, `phone_e164`, `aliases`).
- `DELETE /operator/contacts/{id}`: Remove contact from allowlist.
- `GET /operator/artifacts`: Query tracked desktop artifacts and lifecycle states.
- `GET /operator/whatsapp/limits`: Inspect current WhatsApp hourly and daily quota usage.

### WebSocket Messages
- `{"type": "operator_command", "prompt": "..."}`: Real-time command execution streaming.
- `{"type": "operator_follow_up", "run_id": "..."}`: Complete temporary file review loop.
