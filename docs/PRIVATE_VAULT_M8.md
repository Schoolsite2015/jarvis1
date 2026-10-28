# Private Vault — milestone 8

## 1. Summary

Added exact-approved encrypted corrections and restore history to the Private Vault HUD. Correcting an entry appends a new current version. Restoring an older version appends another version with explicit provenance. Original records, earlier versions and ciphertext preimages remain unchanged. History returns metadata only; revealing any selected current or historical value still requires its own exact T2 approval.

## 2. Files changed

- `backend/vault/history.py`: bounded authenticated chains, atomic schema upgrade, compare-and-swap writes, ciphertext snapshots and durable operation receipts.
- `backend/vault/store.py`: legacy-compatible encryption envelopes and a store-format compatibility gate.
- `backend/vault/service.py`, `backend/api/vault.py`: correction drafts, exact commit/restore approval and scoped history/reveal access.
- `frontend/src/components/VaultPanel.tsx`, `VaultHistoryPanel.tsx`: manual corrections, metadata-only history, explicit restore targets and one selected revealed value.
- Backend/HUD tests, `scripts/verify_vault_history.py`, API auth matrix and command evidence.

Unrelated Android, device routing, receptionist, native-window and robotics changes were preserved and excluded from this commit.

## 3. How to run and verify

Rebuild/relaunch the existing desktop HUD, open **Memory & Files → Private Vault**, and approve a timed unlock. **Correct entry** loads the current label/kind but leaves the private value blank. Enter the new value manually, stage its encrypted draft and approve the exact correction. **View encrypted version history** shows version numbers, dates and actions; select a historical reveal or restore preview as needed. Refresh discards unsaved input and reloads the current catalog.

```powershell
.\.venv\Scripts\python.exe scripts\verify_vault_history.py
```

Actual real-integration output:

```text
PASS real HTTP: four new version routes reject unauthenticated requests
PASS real HUD + SQLite: legacy root remains byte-identical; correction approval atomically adds version 2 and its ciphertext preimage
PASS real HUD: metadata-only history, separately approved historical reveal, and exact restore append version 3 without replacing versions 1 or 2
PASS real restart + HTTP: version 3 and complete lineage persist; stale restore and reveal replay are rejected
PASS real privacy: all disposable labels/values absent from runtime database and backend-log bytes
```

The verifier creates a separate runtime under local AppData. It uses disposable noncredential markers, real Windows DPAPI, SQLite, HTTP, a production frontend build and Chromium. It does not open the user's private vault.

## 4. Tests

Focused commands:

```powershell
pytest -q -c backend/pyproject.toml backend/tests/test_vault.py backend/tests/test_vault_history.py
# Actual output: 74 passed in 41.08s
vitest run src/vault.test.tsx src/vault-history.test.tsx
# Actual output: Test Files 2 passed (2); Tests 14 passed (14)
```

The backend run combines the 40 M7 tests and 34 history tests. These include units and TestClient API integrations with real DPAPI/SQLite, metadata/ciphertext tampering, missing snapshot/version rows, wrong capabilities, exact approval/replay, stale draft and restore targets, cross-entry rejection, the 20-version limit, atomic schema/format rollback, and stop during final verification. The 14 HUD tests use mocked HTTP responses, including six history flows; they are not live backend tests.

The staged production build and separate real acceptance script passed. A locked-state screenshot was visually inspected; no human manual acceptance or screenshot of private values is claimed. The mandatory `scripts/test.ps1` is executed against an isolated export of the staged source with its own local Git index so the baseline scanner can inspect real files. The full run passed 595 backend tests, 86 frontend tests and 54 robotics unit tests. Ruff passed and mypy reported no issues in 180 staged source files. Two robotics browser checks failed with `ERR_CONNECTION_REFUSED` because their required fixture at `http://127.0.0.1:5173/?view=robotics_studio` was unavailable. No robotics fixture was started or separate robotics phase advanced. The entire repository is not claimed green.

## 5. Evidence

Raw command output is captured with `*>&1 | Tee-Object -FilePath docs\evidence\...`:

- `vault-m8-staged-backend.txt`: focused backend tests from the staged export.
- `vault-m8-staged-hud.txt`: the 14 focused HUD tests from that export.
- `vault-m8-staged-build.txt`, `vault-m8-staged-live.txt`: production build and real acceptance.
- `vault-m8-workspace-build.txt`: successful production build with unrelated workspace edits preserved.
- `vault-m8-pipeline.txt`: full mandatory pipeline output, retained locally; unrelated tests emit authentication diagnostics, so broad raw logs are not committed.
- `vault-m8-pipeline-summary.txt`: command-filtered pipeline results and fixture failures.
- `vault-m8-verification.txt`: explicit file scan, source/export match and session-credential exclusion checks.

Tested source export: `C:\Users\pc\AppData\Local\JARVIS\test-runs\vault-m8-staged-e4d7d475204647a9b4b458d815c03de4`.

Real acceptance runtime and locked screenshot: `C:\Users\pc\AppData\Local\JARVIS\test-runs\vault-history-live-081009572e194355a294bb79d3ce0922`.

Pre-edit source backup: `C:\Users\pc\AppData\Local\JARVIS\development-backups\vault-m8-b8bc4d4dfb45`.

## 6. Not done / limitations / known issues

No archive/deletion, import/export, bulk value access, model retrieval, automatic credential use or private form transfer. Limits remain 100 root entries, ten encrypted drafts per lease, and now 20 total versions per entry. Capacity rejection preserves every version. Committed drafts retain their M7 per-lease bound until locking clears them.

Old M7 stores are readable without writes. The first approved correction adds the history tables and changes the compatibility format to 2 in the same transaction. M7 checks for format 1 and therefore refuses the upgraded store on a fresh start. Running multiple backend versions/processes against one store is unsupported. Do not manually downgrade the format field. No reverse-schema migration or legacy-build support after upgrade is provided.

The v1 master-key wrapper, key check and original encrypted row encoding remain unchanged; new history ciphertext uses a separate authenticated-data domain. The prior compatibility format and full parent ciphertext preimage are retained with each operation. A restore changes the logical current version by append; it does not undo the schema upgrade.

DPAPI remains Windows-account protection, not fresh OS authentication or protection against a compromised same-user process. Python/browser memory erasure is not guaranteed. Removing or rolling back both history rows and their matching receipts via offline local access is outside the integrity guarantees; this is not an external tamper-proof ledger. The existing screen shield, timed sessions and exact T4 abandoned-display recovery remain required. General memory wipe still preserves the encrypted vault.

## 7. Security and privacy notes

The four new routes require the desktop bearer plus the timed HUD capability and client binding. Commit/restore always consume exact single-use T2 approvals, including in Turbo. A restore approval binds both the current head and historical source IDs/hashes. The current head is rechecked inside a SQLite write transaction, so an approved stale action cannot create a fork or silently replace a newer correction.

Snapshots contain encrypted bytes and opaque metadata. History responses contain no labels or values; catalog label/kind access remains within the approved timed unlock. Restoring a value decrypts it internally only after approval, then encrypts a fresh node with lineage bound into AES-GCM authenticated data. Values never enter approval arguments, audit details, ordinary memory, FTS, ToolExecutor results or operation receipts. Reveal remains a direct no-store HTTP response for one exact version.

Every append independently reads back and verifies its ciphertext, snapshot and chain. Missing nodes, inconsistent lineage, altered ciphertext or mismatched snapshots fail closed. A final cooperative stop/expiry check runs before SQLite commits; failures roll back DDL, snapshots, records and the format marker together. An already completed atomic commit is not undone by a later stop.

## 8. Decisions and deviations

Added no dependency or external integration. Used immutable append rather than overwriting entries or moving a mutable current pointer. Kept old encrypted root rows and the wrapped master key byte-identical. Added a format gate to prevent an older build from silently presenting the root as current after a correction. The HUD labels a historical reveal distinctly from creating a new version and never prefills the saved private value into a correction form.

## 9. Proposed next phase ("Approved to continue?")

Proposed milestone 9: reversible vault archive/restore and clear retention controls. Ordinary development continuation is already authorized. Exact runtime approvals and separate robotics gates remain mandatory; no additional blanket approval is requested.
