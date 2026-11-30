# Authenticated private handoff receipt review & baseline verification fixes — milestone 11

## 1. Summary

Private Vault Milestone 11 adds authenticated HUD review for `private_handoffs` receipts (`GET /vault/handoff/receipts`) while strictly separating server-side historical claims (`claimed_before_delivery`) from live HUD DOM verification in `<PrivateSandbox>`. Reading receipts verifies AES-GCM ciphertexts, bound AAD metadata, `plan_hash` fingerprints, and blank pre-write snapshots without mutating or migrating `vault.db` and without decrypting entry values or historical/archived labels.

This pass also resolves two baseline runtime/test blockers on this Windows host:
1. `SystemInfoTool.execute` (`backend/tools/builtin/system.py`) previously queried `psutil.disk_usage(psutil.disk_partitions()[0].mountpoint)`, crashing with `FileNotFoundError` when `disk_partitions()[0]` was an inaccessible virtual drive (`C:\Users\pc\AppData\Roaming\pcsuite\VDFS\`). It now prefers accessible fixed partitions and reports `None` honestly if no partition is accessible.
2. `frontend/src/setupTests.ts` binds in-memory Web Storage onto `globalThis` and `window` when Node 26 leaves `localStorage`/`sessionStorage` undefined without `--localstorage-file`, unblocking Vitest storage tests (`vault.test.tsx`, `network-isolation.test.ts`).

## 2. Files changed

- `backend/vault/handoff.py`: added `VaultHandoff.list_receipts`, shared `_receipt_aad`, `_valid_mapping`, and fail-closed `_decode_receipt` verification of ciphertext, AAD, `plan_hash`, destination, and blank pre-write snapshots without creating tables on read.
- `backend/api/vault.py`: added authenticated `GET /vault/handoff/receipts` on the `no-store` `PrivateRoute` router requiring desktop Bearer auth, `X-Jarvis-Vault-Client`, `X-Jarvis-Vault`, and active vault lease.
- `docs/API_AUTH_MATRIX.md`: registered `GET /vault/handoff/receipts`.
- `frontend/src/components/VaultSandboxPanel.tsx` and `frontend/src/components/VaultPanel.tsx`: added `<VaultReceiptReviewPanel>`, lifted live `<PrivateSandbox>` DOM verification state (`SandboxDomStatus`) via `onDomStatus`, separated current live HUD DOM verification from historical server claims (`claimed_before_delivery`), preserved open sandbox visibility during read-only receipt review, and cleared receipt/DOM state on sandbox clear, lock, blur, emergency halt, or unmount.
- `backend/tools/builtin/system.py` and `backend/assistant/local_commands.py`: `_primary_disk_usage()` selects the first accessible partition (preferring `fixed` mounts) and formats missing disk percentage as `"Disk capacity is unavailable."`.
- `frontend/src/setupTests.ts`: fallback Web Storage shim for Node 26+ Vitest jsdom runs where global storage getters return `undefined`.
- `backend/tests/test_vault_handoff.py`, `backend/tests/test_tools.py`, `frontend/src/vault-handoff.test.tsx`, `scripts/verify_vault_handoff.py`, `docs/PRIVATE_VAULT_M11.md`, and raw logs in `docs/evidence/`.
- Pre-existing staged `form-commands` edits and pre-existing unstaged `phone_control`/`receptionist`/`companion_gateway`/`robotics` edits in the shared checkout were preserved untouched.

## 3. How to run and verify

1. Build the frontend HUD and run the real isolated Playwright/Chromium acceptance script (uses disposable LocalAppData storage, isolated FastAPI server, and real Windows DPAPI + SQLite):

```powershell
Push-Location frontend; npm run build; Pop-Location
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -u scripts\verify_vault_handoff.py *>&1 | Tee-Object -FilePath docs\evidence\vault-m11-live-chromium.txt
```

2. In the HUD under **Memory & Files → Private Vault**, preview/approve **Unlock**, then click **Review handoff receipts**:
   - **Current live HUD DOM verification** displays `inactive`, `waiting`, `verified`, `failed`, or `cleared` strictly from the active `<PrivateSandbox>` DOM in the current HUD instance.
   - **Historical handoff claims** displays recorded server claims (`claimed_before_delivery`) separately with `Not verified by historical server claim` whenever a receipt is not the currently open, DOM-verified sandbox in this session (including after sandbox clear, timeout, lock, or backend restart).

3. Run the full verification pipeline:

```powershell
$env:PYTHONUTF8 = '1'
& scripts\test.ps1 *>&1 | Tee-Object -FilePath docs\evidence\vault-m11-pipeline.txt
```

## 4. Tests

- **Backend unit & real DPAPI/SQLite/HTTP integration (`pytest`)**: `866 passed, 1 warning in 245.03s (0:04:05)` inside `docs/evidence/vault-m11-pipeline.txt`, including new cases in `backend/tests/test_vault_handoff.py` (`GET /vault/handoff/receipts` auth & `API_AUTH_MATRIX.md` enforcement, unmigrated-store empty read without file byte change, cross-restart and post-archive persistence without label/value leaks, ordering/session indicators, fail-closed tamper/wrong-capability/wrong-client/lock/kill-switch rejection) and `backend/tests/test_tools.py::test_system_info_tool_skips_inaccessible_virtual_mounts` plus the previously failing `test_agent.py` cases (`test_agent_loop_pause_and_resume`, `test_evaluation_harness_scenarios`, `test_api_agent_endpoints`).
- **Frontend unit/DOM (`vitest`, mocked HTTP & owned jsdom fixture)**: `Test Files 24 passed (24)`, `Tests 135 passed (135)` in `docs/evidence/vault-m11-pipeline.txt`, including two new `src/vault-handoff.test.tsx` tests covering `inactive`/`verified`/`cleared` DOM state separation, `500 / 500` capacity notice, emergency halt cleanup, and late locked response rejection.
- **Static & hygiene gates**: `detect-secrets` clean, `ruff check` (`All checks passed!`), `mypy` (`Success: no issues found in 214 source files`), `npm run build` (`built in 5.82s`, `0 session tokens present in frontend\dist`), and isolated robotics `unittest` (`Ran 54 tests in 17.290s`, `OK`).
- **Real production E2E (`verify_vault_handoff.py`)**: real Chromium + isolated backend passed all HTTP 401 checks, live DOM verification side-by-side with `claimed_before_delivery` receipt review, DOM clearing state separation, 10s expiry, lock handshake, and post-restart Chromium receipt review with zero private marker bytes in SQLite/logs (`docs/evidence/vault-m11-live-chromium.txt`).
- **Full `scripts\test.ps1` pipeline overall exit status**: exited `1` solely due to the pre-existing `[8/9]` robotics step-count assertion (`AssertionError: Expected step count 760, got 825` at `scripts\test_robotics_fix3_mesh_accuracy.py:245`), while `[9/9]` `Robotics Cluster R3.1 Viewer v2` passed (`0` accessibility violations, `0` console errors).

## 5. Evidence

- `docs/evidence/vault-m11-live-chromium.txt`:
```text
REAL isolated runtime: C:\Users\pc\AppData\Local\JARVIS\test-runs\vault-handoff-live-840cc43a1d04437a8b43189f1b4712e6
PASS real HTTP: all private handoff routes reject missing desktop authentication
PASS real T2 HUD + Chromium: exact selected current fields delivered once, native values verified; unselected field blank; denial wrote nothing; source ciphertext unchanged
PASS real containment: fixed readonly text fields, script/form-disabled iframe, CSP network probe denied, private display shield retained
PASS real read-back and clearing: changed field detected, all values cleared, ten-second timeout removed sandbox, lock acknowledged only after private display removal
PASS real restart/privacy: three encrypted claims persist, old delivery cannot resume, all private labels/values absent from database and backend-log bytes
```
- `docs/evidence/vault-m11-pipeline.txt`: raw `Tee-Object` output recording `detect-secrets` `[PASS]`, Ruff `All checks passed!`, Mypy `Success: no issues found in 214 source files`, Pytest `866 passed, 1 warning in 245.03s`, Vite `built in 5.82s` + `0 session tokens`, Vitest `24 passed (24)` / `135 passed (135)`, Robotics unittest `Ran 54 tests in 17.290s`, `[8/9]` pre-existing `AssertionError: Expected step count 760, got 825`, and `[9/9]` `Robotics Cluster R3.1 Viewer v2` `[PASS]`.

## 6. Not done / limitations / known issues

- Receipt deletion, pagination beyond `MAX_RECEIPTS = 500`, historical DOM replay, and receipt export remain unimplemented by design; when `500` receipts exist, existing evidence is preserved and new handoffs refuse until recovery/future design.
- Receipt metadata exposes `entry_id`, `record_hash`, and `lifecycle_hash` rather than decrypting historical or archived entry labels; active labels appear in the HUD only when `entry_id` matches a currently active unlocked entry version.
- Pre-existing staged `form-commands` edits and unstaged `phone_control`/`receptionist`/`companion_gateway`/`robotics` changes remain in the working tree/index uncommitted so unrelated work was not overwritten or prematurely committed.
- Physical Android `0.6.0` acceptance remains blocked (`adb devices` shows 0 connected devices) and `[8/9]` `scripts\test_robotics_fix3_mesh_accuracy.py` still fails (`Expected step count 760, got 825`) under pre-existing robotics edits.

## 7. Security and privacy notes

- `GET /vault/handoff/receipts` enforces desktop Bearer authentication, strict Host/Origin/CORS checks, valid UUID `X-Jarvis-Vault-Client`, valid `X-Jarvis-Vault` capability, active lease checks, emergency kill switch enforcement, and `Cache-Control: no-store` on both success and failure responses.
- Stored receipt verification recomputes AAD `["jarvis-private-handoff-1", identity, operation_id, plan_id, created]` and verifies `fingerprint(plan) == plan_hash`, `status == "claimed_before_delivery"`, destination, and blank pre-write snapshot markers; any mismatch fails closed (HTTP 409) without returning tampered fields.
- Private entry values and decrypted historical/archived labels never leave the vault store into receipts, chat, TTS, audit logs, confirmation tickets, tools, or local model prompts.

## 8. Decisions and deviations

- Exposed receipt review via an explicit on-demand **Review handoff receipts** control (`GET /vault/handoff/receipts`) rather than eager fetching on unlock, avoiding extra plaintext/metadata exposure when reviewing vault entries and keeping M7–M10 unlocked HUD tests minimal.
- Allowed read-only `/vault/handoff/receipts` loading to keep an already open `<PrivateSandbox>` mounted while resetting live DOM verification status to `cleared`/`inactive` immediately on clear, close, lock, blur, or emergency halt.
- Used a conditional in-memory `Storage` polyfill in `frontend/src/setupTests.ts` (active only when `typeof globalThis.localStorage === "undefined"`) rather than Node CLI flags so both `npm test` and `scripts\test.ps1` work uniformly under Node 26 without breaking older Node runtimes.
- Removed the earlier assumption that `psutil.disk_partitions()[0]` is always mounted/accessible on Windows; `SystemInfoTool` now scans partitions preferring `fixed` mounts.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already approved. Candidate next steps:
1. Reconcile and commit the staged `form-commands` work and Vault M11 + baseline fixes into clean focused commits (excluding unrelated `robotics` work).
2. Advance live website form-filling / receipt observability in the form-command workflow (`backend/forms/live.py` + HUD) or physical Android `0.6.0` verification once the phone is connected via USB/ADB.
3. Address `[8/9]` `scripts\test_robotics_fix3_mesh_accuracy.py` only under a separate approved robotics gate.
