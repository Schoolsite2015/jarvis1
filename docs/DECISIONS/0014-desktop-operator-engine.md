# ADR 0014: Desktop Operator Engine, Declarative Workflows, and Scoped Trust Grants (Phase 10B)

## Status
Accepted

## Context
JARVIS requires natural-language control of the user's local Windows PC across English and Hinglish ("Open Notepad, write notes, save as notes.txt on Desktop and remind me to check it in 10 minutes", "WhatsApp Rahul ko bol class 3 baje hai").
The subsystem must achieve real productivity while strictly honoring the permanent security contract in `AGENTS.md`:
1. **Zero Fake Executions**: All desktop actions execute through real Win32/UIA APIs or direct OS file operations with independent post-condition verification.
2. **Permission Model & Non-Bypassable Tiers**:
   - T0/T1 (read-only, open app, window control) auto-allowed or granted via Turbo+ scoped trust grants.
   - T2 (modifying files, state changes) auto-allowed under valid scoped trust grants or routed through `ConfirmationBroker`.
   - **T3 (WhatsApp sends, external side-effects) and T4 (Recycle Bin file deletes) can NEVER be bypassed by trust grants, Turbo mode, or prompt injection.** Explicit human confirmation is strictly mandatory.
3. **Protected Process & Password Shielding**:
   - Explicit security blocklist refusing password managers (Bitwarden, 1Password, KeePass), credential vaults, UAC elevation dialogs, Windows Security, and masked password UI controls.
4. **WhatsApp Desktop Integration**:
   - Interacts via the official desktop protocol URI (`whatsapp://send`) and verifies target chat in UIA headers.
   - Contact resolution against local phone allowlist (`operator_contacts`).
   - Hard rate limiting enforced at the database level: max 10 messages/hour, max 40 messages/day, 10-second cooldown between sends.
   - Standalone verification script (`scripts/verify-whatsapp.ps1`) for self-chat verification.
5. **Notepad & Text File Lifecycle**:
   - Fast direct-write path with disk content & SHA-256 hash verification.
   - UIA fallback typing with Unicode / Hindi Devanagari character support.
   - "Check later, then ask before deleting" lifecycle: creates scheduled reminder, transitions run to `waiting_user`, and upon completion requests T4 confirmation to move file to Windows Recycle Bin via `send2trash` with a safety rollback snapshot.
6. **Unified Storage & Registry**:
   - SQLite migration 0006 adds `operator_artifacts`, `operator_contacts`, `trust_grants`, `operator_workflow_runs`, and `whatsapp_usage_log`. Included in full system wipe routines.

## Decision
1. **Slot & Intent Extractor (`backend/operator/slots.py`)**:
   - Robust rule-based and regex engine extracting structured slots (`file_name`, `folder`, `content`, `contact`, `message`, `time_expr`, `window_action`, `app`) from both English and Hinglish commands.
   - Handles underspecified requests by populating `missing_slots` and generating natural clarification questions.
2. **8 Declarative Workflow Recipes (`backend/operator/recipes/*.json`)**:
   - Modular JSON recipes defining steps, tools, arguments, and post-step verification strategies.
   - Steps independently verify file creation, text integrity, and window states.
3. **Turbo+ Scoped Trust Grants (`backend/storage/operator.py` & `engine.py`)**:
   - Time-limited grants scoped to specific directories or applications.
   - Enforces expiration timestamps and revocability; grants capped at max T2 tier (T3/T4 requests always prompt).
4. **Desktop Operator Engine (`backend/operator/engine.py`)**:
   - Orchestrates recipe step execution, evaluates active trust grants, invokes `ConfirmationBroker` when confirmation is needed, and manages the follow-up review-and-delete state machine.
5. **REST API & Auth Matrix**:
   - 11 new REST endpoints authenticated via Bearer token:
     `/operator/command`, `/operator/follow-up/done`, `/operator/recipes`, `/operator/workflows`, `/operator/workflows/{id}`, `/operator/grants` (GET, POST), `/operator/grants/{id}/revoke`, `/operator/contacts` (GET, POST), `/operator/contacts/{id}` (DELETE), `/operator/artifacts`, `/operator/whatsapp/limits`.
   - Updated `docs/API_AUTH_MATRIX.md` with all routes and WebSocket message types.
6. **Frontend HUD Operator Panel (`frontend/src/components/DesktopOperatorPanel.tsx`)**:
   - Integrated under `ACTIVITY` -> `Operator` tab in the simplified HUD.
   - Sub-tabs for Command Dispatch & Workflow runs, Turbo+ Trust Grants, Contacts Allowlist, Artifact Registry, and WhatsApp rate limits.

## Consequences
- Natural-language commands in English and Hinglish seamlessly execute verified multi-step PC operations.
- WhatsApp automation is strictly constrained by allowlisted contacts, hard rate limits, and non-bypassable T3 confirmation.
- Files created during temporary tasks have full lifecycle management with scheduled review and safe Recycle Bin deletion.
- Password managers, system security dialogs, and credential fields are completely shielded from automated UI interaction.
