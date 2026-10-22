# JARVIS Permission & Security Matrix

## 1. Permission Tier Hierarchy

| Tier | Name | Classification | Default Action | Confirmation Requirement |
|---|---|---|---|---|
| **T0** | Read-Only Safe | Non-sensitive system queries, current time, JARVIS status, task list | Auto-allowed | None |
| **T1** | Low-Risk Local | Open allowlisted app/folder, set volume, create local reminder | Auto-allowed | Allowed if tool is enabled in config |
| **T2** | State Modification | Create/move/rename local files, edit non-critical documents, update settings | Guarded | Interactive UI preview + Confirmation prompt (Bypassed only in scoped Turbo Mode) |
| **T3** | External Side Effects | Send emails/messages, post online, make API requests with side effects, telephony calls | Restricted | **Strict**: Full preview of recipient, payload, and actions. Always confirmed. Never auto-approved |
| **T4** | Destructive / High Impact | Delete files, terminate processes, modify system settings, uninstall software | Critical | Explicit confirmation showing consequences. Only reversible operations (Recycle Bin / snapshots) |
| **FORBIDDEN**| Illegal / Malicious | Credential scraping, keylogging, stealth recording, bypassing auth/security | Prohibited | **Hardcoded block. No configuration or mode can enable these.** |

## 2. Autonomy Levels

1. **Ask-Everything**:
   - T0 is auto-allowed.
   - All T1, T2, T3, and T4 actions trigger an explicit confirmation prompt.
2. **Balanced (Default)**:
   - T0 and enabled T1 actions execute automatically.
   - T2 actions require preview and approval.
   - T3 and T4 actions strictly require approval.
3. **Turbo**:
   - Temporarily relaxes confirmations for T1 and T2 actions *only* inside explicitly pre-approved directory paths and application allowlists.
   - Active only for a bounded duration with a visible countdown timer in the UI.
   - **T3, T4, and FORBIDDEN actions remain strictly protected and cannot be bypassed.**

## 3. Path & Executable Allowlists
- File paths are resolved to their canonical paths before access.
- Symlinks, directory traversal (`..`), UNC network paths, and 8.3 short names are explicitly rejected.
- Only executables matching the exact absolute path specified in `config/allowlists.json` can be launched.

## 4. Phase 9.5 Security Hardening Additions
- **Universal API Bearer Auth**: All REST endpoints (except minimal `/health`) require `Authorization: Bearer <token>` using a 32-byte secret stored outside the repo.
- **Tainted Turn Demotion**: If an agent turn ingests external web content, search results, or uploaded documents, it is tagged `tainted=True`. Tainted turns demote all T1 actions to require explicit confirmation broker tickets before execution.
- **Confirmation Broker**: Standalone broker issues time-bounded approval tickets. Once approved, the ticket ID must be presented to execute T2+ operations. Unapproved execution attempts are refused.

## 5. Phase 10B Desktop Operator & Turbo+ Scoped Trust Grants
- **Turbo+ Scoped Trust Grants**: Users can grant temporary execution privileges to specific target folders (e.g. `C:\Users\pc\Desktop`) or specific applications.
- **Strict Tier Cap**: Trust grants can only auto-allow actions up to tier **T2**.
- **Non-Bypassable T3 / T4 Policy**: Sending messages externally (WhatsApp via T3) and deleting files (moving to Recycle Bin via T4) **CANNOT** be auto-approved by trust grants or Turbo mode. They always mandate an explicit human confirmation ticket with full preview.
- **Security Blocklist**: Native automation refuses to target password managers (Bitwarden, KeePass, 1Password, etc.), elevation dialogs (UAC), or UI controls identified as masked passwords, PINs, or secrets.
- **WhatsApp Rate Limiting**: Database-enforced hard ceiling of 10 messages/hour and 40 messages/day, plus a 10-second cooldown between sends. Only allowlisted contacts can be targeted.
