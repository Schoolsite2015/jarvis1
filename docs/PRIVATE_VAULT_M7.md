# Private Vault — milestone 7

## 1. Summary

Added an explicitly user-entered Windows vault in Memory & Files → Private Vault. Labels, kinds and values are encrypted separately from general assistant memory. Each create/unlock, immutable save and single-entry reveal requires an exact T2 broker ticket. Unlock lasts 120 seconds; a revealed value hides after ten seconds. There is no model/tool plaintext interface.

Display protection is durable: expiration, emergency stop and backend restart revoke access without silently releasing screen/UI shielding. The original HUD can acknowledge clearing its display using its existing capability, even after access expires. Abandoned displays require a separate exact T4 recovery approval listing their opaque client IDs; recovery retains a display-claim snapshot and preserves all encrypted entries.

## 2. Files changed

- `backend/vault/`: current-user DPAPI wrapping, authenticated AES-GCM envelopes, local SQLite storage, encrypted drafts, timed capabilities and durable display claims.
- `backend/api/vault.py`: eight desktop-authenticated routes. Private bodies use bounded, input-free validation errors and private responses use no-store headers.
- `backend/security/private_mode.py`, capture/browser/UIA/operator guards, kill-switch and startup/shutdown integration: serialize capture against private display opening, refuse UI operations while shielded, restore claims before accepting clients, and revoke keys on stop.
- `frontend/src/components/VaultPanel.tsx` and App: manual entry, exact action previews, masked input, single-entry display, timed clearing and T4 recovery. Memory Center and form messages distinguish the available vault from unavailable private form transfer.
- Backend/HUD tests, `scripts/verify_vault.py`, `docs/API_AUTH_MATRIX.md` and curated command evidence.

Unrelated Android, receptionist, device-routing and robotics edits were excluded from the staged implementation.

## 3. How to run and verify

Restart the backend and rebuild/relaunch the HUD through the existing desktop launcher. Open **Memory & Files → Private Vault**. Initially the store is not created. Preview and approve creation/unlock, enter a label and masked value, stage the encrypted draft, and approve that exact save. Preview and approve one selected reveal when needed. Lock clears the display before acknowledging release of its shield.

Real isolated acceptance command:

```powershell
.\.venv\Scripts\python.exe scripts\verify_vault.py
```

Actual final output includes:

```text
PASS real HTTP: all eight vault routes reject unauthenticated requests
PASS real HUD + SQLite: preview creates no entry; approval saves one verified ciphertext entry
PASS real HUD: exact single-entry reveal automatically hides after ten seconds
PASS real backend restart: current-user DPAPI reopens persisted ciphertext; reveal ticket replay is rejected
PASS real restart privacy: abandoned display claim stays shielded; exact T4 recovery preserves the entry and a display-claim snapshot
PASS real storage/log privacy: disposable label and value absent from all runtime DB and backend log bytes
```

The verifier uses disposable noncredential markers, a new local AppData runtime, the production frontend build, real Chromium, HTTP, SQLite and Windows DPAPI. It never reads or changes the user's vault.

## 4. Tests

Final focused commands, run from an isolated export of the staged source:

```powershell
pytest -q -c backend/pyproject.toml backend/tests/test_vault.py backend/tests/test_tools.py
# Actual output: 59 passed in 22.13s
vitest run src/vault.test.tsx src/form-handoff.test.tsx src/form-review.test.tsx src/personal-center.test.tsx
# Actual output: Test Files 4 passed (4); Tests 24 passed (24)
```

The 40 vault backend tests mix units, TestClient API integrations, real DPAPI, SQLite persistence/reopen checks and a real Windows junction fixture. They cover authentication and matrix entries, exact T2/T4 approvals, Turbo non-bypass, replay, tampering, expiry, wrong capabilities, key revocation, damaged stores, cloud/redirect paths, screenshot/OCR/UIA refusal, in-flight browser work, duplicate-write readback, general-wipe exclusion and durable claim recovery. The eight vault HUD tests use a mocked HTTP server; the other sixteen selected HUD tests cover adjacent existing features. They are not live backend tests.

Ruff passed and mypy reported no issues in 178 staged source files. The production build and `scripts/verify_vault.py` passed against the isolated staged export. A locked-state screenshot was visually inspected; no screenshot of revealed content was saved. No human manual acceptance is claimed.

The mandatory `scripts/test.ps1` was executed in both the shared workspace and isolated staged export. The final staged release run passed 561 backend tests, 80 frontend tests and 54 robotics unit tests. Its two browser-based robotics checks failed because their expected fixture at `http://127.0.0.1:5173/?view=robotics_studio` was not running (`ERR_CONNECTION_REFUSED`). These fixtures were not started and no robotics phase was advanced. The entire repository is not claimed green.

## 5. Evidence

Raw, unedited command output saved using `*>&1 | Tee-Object -FilePath docs\evidence\...`:

- `vault-m7-release-backend.txt`: final 59-test vault/file-tool backend run.
- `vault-m7-release-hud.txt`: final selected 24-test HUD run.
- `vault-m7-workspace-release-build.txt`: production TypeScript/Vite build of the shared workspace. The staged build passed in the full release pipeline; the shared build also passed with unrelated work preserved.
- `vault-m7-release-live.txt`: real HUD/HTTP/DPAPI/SQLite and restart acceptance.
- `vault-m7-release-verification.txt`: explicit file scan, staged/export byte comparison and local session-credential exclusion checks.
- `vault-m7-pipeline-summary.txt`: filtered command output showing final mandatory pipeline passes and fixture failures.
- `vault-m7-release-pipeline.txt`: complete mandatory final pipeline output, retained locally. Broad raw logs are not included in the commit because unrelated tests emit authentication diagnostics.

Tested source export: `C:\Users\pc\AppData\Local\JARVIS\test-runs\vault-m7-staged-5170fd99f6c04239928c8275e287370a`.

Real final runtime and locked screenshot: `C:\Users\pc\AppData\Local\JARVIS\test-runs\vault-live-75add66bcb224c31a10641d444899b6f`.

Pre-edit source backup: `C:\Users\pc\AppData\Local\JARVIS\development-backups\vault-m7-398ef244e384`.

## 6. Not done / limitations / known issues

No entry editing, archive/deletion, bulk reveal, import/export, password-manager access, automatic credential use, model retrieval, private form handoff or external submission. General memory wipe explicitly preserves the encrypted vault and revokes its active lease. Capacity is 100 immutable entries and ten encrypted drafts per lease; label length is 80 characters and value length is 2,048 characters. Label/kind catalog access is covered by the timed unlock consent; every value reveal needs another exact approval.

Windows account protection is not fresh Windows authentication, MFA, protection against an already compromised same-user process, or portable recovery. Account/DPAPI key loss may make the vault unrecoverable. Python, cryptographic-library and browser memory copies cannot be guaranteed erased; mutable retained master-key bytes are zeroed on revocation. Visible text and explicitly entered input necessarily exist transiently in HUD/HTTP process memory. Counts, IDs, timestamps, ciphertext hashes and capability digests are metadata; labels, kinds and values are encrypted at rest. Whole-store rollback/deletion by an attacker with local write access is not detected. One backend process per store is supported.

If the private store or display metadata is corrupt, storage is reported unavailable and screen/UI capture fails closed. Do not remove display claims to bypass protection. Close or clear every old Vault HUD before approving T4 recovery. Recovery of a damaged encrypted store and a HUD for restoring a display-claim snapshot are not implemented.

## 7. Security and privacy notes

The master key is random and wrapped with current-user DPAPI without the machine-wide flag; authenticated AES-GCM binds each ciphertext to the vault ID, entry ID, creation timestamp, part and format. [Microsoft DPAPI documentation](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) describes its Windows-account scope. DPAPI is not presented as interactive reauthentication.

Runtime path is `<configured local secrets_dir>\private_vault\vault.db`, validated under local AppData, outside cloud-synced locations and without UNC, traversal, short-name or reparse redirects. No plaintext key file or vault content enters general memories, FTS, tool receipts, approval arguments, chat or audit details. Creates retain an atomic null preimage and ciphertext receipt; duplicate success requires a fresh readback of the persisted entry. No existing entry is overwritten. Generic file tools reject the reserved private vault directory, including copy and write destinations.

Capabilities are random, bound to one HUD client and session, retained only in browser memory, and checked in addition to the desktop bearer. Only their digests persist in display claims. Plaintext reveal responses are never cached by ToolExecutor or `execute_once`. The model cannot enumerate labels or retrieve values through a vault tool. All external/destructive safeguards remain in force; no credentials or real identity values were used in acceptance tests.

## 8. Decisions and deviations

Used the existing cryptography dependency and standard-library Windows APIs; added no dependency or cloud integration. Kept the first vault append-only and HUD-only to preserve the plaintext boundary. Added durable display recovery within this milestone after identifying the restart privacy gap, rather than releasing protection on restart. Fixed the unlock/catalog UI race found by actual production-browser acceptance.

The export is a source snapshot, not a Git worktree. The pipeline's baseline scanner cannot inspect its Git index, so its nominal pass line is not relied on. A separate `detect-secrets scan --all-files` explicitly checks staged files, and staged blobs/build artifacts are checked for known local session credentials without printing them.

## 9. Proposed next phase ("Approved to continue?")

Proposed milestone 8: exact-approved encrypted entry corrections with immutable version history and rollback verification. Ordinary development continuation is already authorized. Runtime T2/T3/T4 approvals and separate robotics gates remain mandatory; no additional broad approval is requested.
