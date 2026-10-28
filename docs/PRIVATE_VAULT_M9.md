# Private Vault — milestone 9

## 1. Summary

Added reversible archiving and manual review dates to the Private Vault HUD. Archiving always requires exact T4 approval, removes the entry from the active catalog, blocks every current/historical value, correction and content-history entry point, and invalidates its encrypted drafts. Restoring an archive and changing a review date require exact T2 approvals. All content versions remain encrypted and unchanged.

Review dates flag manual attention in the displayed review timezone. They do not schedule deletion, reveal values, send notifications or recover storage capacity. An archived catalog provides the owner with current label/kind and retention metadata only, so the correct entry can be restored.

## 2. Files changed

- `backend/vault/lifecycle.py`: authenticated append-only lifecycle events, ciphertext snapshots, independent receipts, bounded transitions and format-3 migration.
- Vault store/history/service and API: central archived-root rejection, lifecycle-bound approvals, draft invalidation, archived catalog and exact-tier actions. Late loss of required schema revokes active access.
- `VaultPanel.tsx`, `VaultRetentionControls.tsx`: separate active/archived views, exact target previews, manual review dates and clear retention/capacity text.
- Backend/HUD tests, `scripts/verify_vault_lifecycle.py`, API authentication matrix and command evidence.

Unrelated Android, native-window, device-routing, receptionist and robotics work was preserved and excluded from this milestone.

## 3. How to run and verify

Rebuild/relaunch the existing desktop HUD and open **Memory & Files → Private Vault**. Approve a timed unlock. Select **Preview archive entry · T4**, review the exact root/current-version target and consequences, and explicitly approve it. Open **Archived entries** to identify and restore the entry through its T2 preview. Changing or clearing a date also has an exact T2 preview; the archived state does not change when a review date changes.

```powershell
.\.venv\Scripts\python.exe scripts\verify_vault_lifecycle.py
```

Actual production-integration output:

```text
PASS real HTTP: archive catalog and lifecycle actions reject unauthenticated requests
PASS real T4 HUD + SQLite: preview makes no migration; approval archives both versions, preserves ciphertext/key/receipts and blocks value/history access
PASS real T2 HUD: archived review changes preserve data, restoration invalidates old approvals, and format-3 corrections/reveals work
PASS real restart: lifecycle, review date and three content versions persist; no automatic deletion occurred
PASS real privacy: all disposable labels/values absent from database and backend-log bytes
```

The verifier creates its own local AppData runtime and disposable noncredential entries. It uses real Windows DPAPI, SQLite, HTTP, a production frontend build and Chromium. It never opens the user's private vault. It instruments only its own disposable HUD capability for authenticated acceptance requests, without logging it.

## 4. Tests

Focused commands:

```powershell
pytest -q -c backend/pyproject.toml backend/tests/test_vault.py backend/tests/test_vault_history.py backend/tests/test_vault_lifecycle.py
# Actual output: 110 passed in 66.07s
vitest run src/vault.test.tsx src/vault-history.test.tsx src/vault-lifecycle.test.tsx
# Actual output: Test Files 3 passed (3); Tests 20 passed (20)
```

The backend tests combine the existing 74 vault cases and 36 lifecycle cases. These mix units and TestClient integrations using real DPAPI/SQLite. They cover unconditional T4/T2 approval in Turbo and with trust, denied/stale/replayed actions, exact dates and targets, all archived access paths, draft invalidation, approval invalidation across archive/restore, ciphertext and receipt tampering, missing tables/records, audit failure, expiry/stop, migration rollback, the released M8 CHECK constraint, and the reserved final restoration slot.

The 20 HUD tests use mocked HTTP responses, including six lifecycle flows. Separate real production acceptance verifies the tier written to audit records, untouched original ciphertext/key, retained migration backup, blocked archived access, approved restoration, format-3 corrections and restart persistence. A locked-state screenshot was visually inspected; no human manual acceptance or screenshot of private values is claimed.

The mandatory `scripts/test.ps1` runs against an isolated copy of the staged source with a local Git scan index. The full run passed 631 backend tests, 92 frontend tests and 54 robotics unit tests. Ruff passed and mypy reported no issues in 182 staged source files. Two robotics browser checks failed with `ERR_CONNECTION_REFUSED` because their expected fixture at `http://127.0.0.1:5173/?view=robotics_studio` was unavailable. No robotics fixture was started or separate robotics phase advanced. The entire repository is not claimed green.

## 5. Evidence

Command output is captured directly using `*>&1 | Tee-Object -FilePath docs\evidence\...`:

- `vault-m9-staged-backend.txt`, `vault-m9-staged-hud.txt`: focused staged-source tests.
- `vault-m9-staged-build.txt`, `vault-m9-staged-live.txt`: production build and real acceptance.
- `vault-m9-workspace-build.txt`: shared-workspace production build with unrelated changes preserved.
- `vault-m9-pipeline.txt`: full mandatory output retained locally; broad logs are not committed because unrelated tests emit authentication diagnostics.
- `vault-m9-pipeline-summary.txt`: command-filtered pipeline results and failures.
- `vault-m9-verification.txt`: file scan, tested-source comparison and known session-credential exclusion checks.

Tested export: `C:\Users\pc\AppData\Local\JARVIS\test-runs\vault-m9-staged-1a72379030cd41f49b2fd92db72dd2e7`.

Real acceptance runtime and locked screenshot: `C:\Users\pc\AppData\Local\JARVIS\test-runs\vault-lifecycle-live-758fb2f866ed4b9d86e3685f03ff8645`.

Pre-edit source backup: `C:\Users\pc\AppData\Local\JARVIS\development-backups\vault-m9-1623f0c1a0be`.

## 6. Not done / limitations / known issues

No permanent deletion, automatic cleanup, import/export, model value retrieval or credential/form use. Archive restoration changes accessibility, not content: it does not append a content version or delete any prior version. Archiving does not retract information already delivered to a display; this HUD clears its revealed value before presenting the archive preview.

Limits are 100 root entries including archives, 20 content versions per entry and 50 archive/review changes per entry. The last lifecycle slot is reserved for restoration, so normal API actions cannot exhaust the ledger while leaving an archive without a restoration slot. Reaching the limit preserves all encrypted data; compaction is not implemented.

Review dates use the existing scheduler timezone helper, currently `Asia/Kolkata`, which is shown in the HUD. Empty means no review date. The due flag is computed when read; there is no background retention job. Review dates are encrypted in the lifecycle ledger but intentionally visible in the exact approval and audit metadata. Private labels and values remain excluded from those records.

Only one backend process/version may operate on a store. The first approved lifecycle write upgrades its compatibility format to 3 so fresh M7/M8 starts refuse it. A format-3 store is not supported by older builds; do not manually change its format. If an older receipt table exists, it is renamed to `version_changes_m8_snapshot`, copied and independently verified before format-3 writes proceed. The old copy is retained. A reverse migration or backup-restoration HUD is not implemented.

DPAPI remains Windows-account protection, not fresh OS authentication or protection against a compromised same-user process. Python/browser memory erasure cannot be guaranteed. A coordinated offline rollback/removal of both events and matching receipts is outside these integrity guarantees; this is not an external tamper-proof ledger. General memory wipe preserves the vault and revokes its active lease. The existing durable display shield and exact T4 abandoned-display recovery remain required.

## 7. Security and privacy notes

`GET /vault/archived` and `POST /vault/lifecycle` require the desktop bearer plus timed HUD capability and client binding. The lifecycle action allowlist assigns tiers server-side: archive is always T4, restore/review are T2. Each ticket binds action, current head ID/hash, lifecycle state hash, lease, client and applicable review date. Turbo and scoped trust do not bypass these tickets.

Archive state is authenticated with a separate AES-GCM domain binding vault ID, root, event ID/sequence, parent hash, approval operation and creation timestamp. Events and independent receipts append atomically with encrypted-state/ciphertext preimages. Missing or inconsistent rows, snapshots or tags fail closed. Wrapped key, key-check ciphertext and original content rows are unchanged by lifecycle writes. Receipt migration, events, snapshots and format changes roll back together on failure or a cooperative stop before commit.

Central history access rejects archived roots; the catalog exposes them only through the separate metadata view. Reveal, correction and historical-restore approvals also bind lifecycle state, so an archive/restore cycle cannot reactivate an older approval. All drafts for an archived root are removed. Required-schema loss after unlock revokes the retained key. Labels/values never enter approval arguments, audit details, ordinary memory, FTS, model tools or lifecycle receipts.

## 8. Decisions and deviations

Added no dependency or external integration. Chose reversible archive state and manual-review flags rather than destructive deletion or an automatic purge policy. Retained the released M8 receipt table as a migration snapshot instead of discarding it. Added late-schema-loss revocation and lifecycle-bound approval checks after identifying the risks of an already unlocked store and approvals surviving an archive cycle.

## 9. Proposed next phase ("Approved to continue?")

Proposed milestone 10: selected-field handoff to a local form sandbox with exact approval and continued privacy shielding; external submission and masked password-field automation remain excluded. Ordinary development continuation is already authorized. Runtime T2/T3/T4 confirmations and separate robotics gates remain mandatory; no further blanket approval is requested.
