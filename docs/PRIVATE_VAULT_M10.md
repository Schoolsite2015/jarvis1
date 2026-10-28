# Selected-field private HUD sandbox — milestone 10

## 1. Summary

The Private Vault can deliver explicitly selected current noncredential entries to three fixed blank fields in an inert local document inside the shielded HUD. An exact T2 approval precedes every delivery. The HUD performs native DOM writes and separate read-back checks, then clears the private sandbox after ten seconds or on lock, blur, stop or panel exit. This is a local rehearsal, not a live website fill.

Acceptance covers selection and exact approval, stale/version/archive rejection, encrypted pre-write snapshots, one-use delivery, independent DOM verification, network containment, durable restart behavior and plaintext hygiene. No new dependency, service, integration or robotics phase is introduced.

## 2. Files changed

- `backend/vault/handoff.py`: bounded metadata plans, matching noncredential kinds/current versions, lifecycle binding, encrypted blank-field snapshots and durable at-most-once claims.
- `backend/vault/service.py`: revoke all transient handoff plans with the timed key lease.
- `backend/api/vault.py`, `docs/API_AUTH_MATRIX.md`: two authenticated, no-store direct HUD routes; exact broker approval with safe audit arguments.
- `frontend/src/components/VaultSandboxPanel.tsx`, `VaultPanel.tsx`: explicit field selection, exact source/version preview, inert private iframe, native write/read-back, fresh recheck and clearing.
- Backend and mocked frontend tests, `scripts/verify_vault_handoff.py`, this report and raw evidence. Unrelated shared-workspace changes are excluded from the commit.

## 3. How to run and verify

Rebuild/restart JARVIS. Open **Memory & Files → Private Vault**, preview and approve unlock, then choose a current entry under **identity sandbox source**, **contact sandbox source** or **note sandbox source**. Kinds must match their fixed destination. Credential entries and archives are excluded. Leave unwanted destinations blank.

Choose **Preview selected private handoff · T2**, review the selected labels, exact version IDs and fixed local destinations, then approve or deny. Values remain masked in the preview; the ticket binds their exact encrypted versions. Approval creates an encrypted blank-field snapshot and claim before any value is decrypted for delivery. **Recheck private sandbox** reads the actual current DOM again. Changed/unavailable values clear every field. **Clear private sandbox now** removes the document immediately.

The supported values are single-line strings of 1–250 characters with no ASCII control characters. Unsupported values fail without echoing them. Delivery claims remain consumed even if a later decrypt/size check or response fails. Prepare a fresh selection and approval after inspecting the outcome; replay never resends private values.

Reproduce the owned production acceptance from a clean source checkout:

```powershell
npm --prefix frontend run build
.venv/Scripts/python.exe -u scripts/verify_vault_handoff.py *>&1 | Tee-Object -FilePath docs/evidence/vault-m10-staged-live.txt
```

The verifier creates only disposable markers and its own backend, Chromium context and runtime under LocalAppData. It uses real HTTP, DPAPI, SQLite and the production React HUD. It never accesses a user account, credential, document or external website. Spawned helpers are stopped on completion/failure.

## 4. Tests

The 33 new backend cases use actual Windows DPAPI, SQLite and authenticated TestClient HTTP. They cover missing authentication/matrix entries; preview/denial without value decryption or receipt creation; snapshot persistence before decryption; all three fields; unchanged source ciphertext and wrapped key; exact tickets despite Turbo/trust; wrong client/capability/lease; expiry, lock and emergency stop; stale heads, kind mismatch, credentials, archives and archive cycles; invalid/duplicate selections; plan capacity; audit failure; transaction rollback on stop; failed delivery consumed conservatively; unsupported values; and restart without automatic delivery.

Six mocked HTTP/DOM frontend cases cover explicit selection, credential/archive omission, masked exact previews and denial, double-click prevention, clearing before lock acknowledgement, late responses after emergency halt, changed DOM detection, ten-second clearing and clearing retained input nodes on unmount. jsdom uses an explicitly owned input fixture because it does not load iframe srcdoc; these tests do not claim browser isolation.

Real Chromium acceptance verifies native values for the two selected fields and an empty third field, readonly text controls, no script/form/action elements, sandbox flags, CSP and a denied network probe. It independently checks SQLite claims/source bytes, denial without writes, replay refusal, actual timeout and lock, then restarts the backend and checks durable claims and plaintext absence from database/log bytes. The locked HUD screenshot was visually inspected; no private value is captured in that image. No real external-site, model-quality, accessibility or human-entered secret acceptance is claimed.

The exact staged-source vault regression command passed **143 tests in 89.88 seconds**. The initial mandatory full pipeline passed **664 backend tests**, **98 frontend tests**, a production build/token-hygiene check and **54 isolated robotics unit tests**. It exposed missing return annotations in two new test helpers; those were fixed, and the complete staged backend now passes mypy across **184 source files**. Ruff also passes.

The final full pipeline, after the helper and preview-copy fixes, passed lint/types/build/token hygiene, **98 frontend tests** and **54 isolated robotics unit tests**, but recorded **663 backend tests passed and one unrelated robotics cancellation stress timeout** (`test_client_abort_mid_request`, subsequent `state` request exceeded five seconds). The single failing case passed on an isolated recheck: **1 passed in 4.98s**. That recheck does not erase the full-run failure. The two separate robotics browser checks require a fixture on port 5173 and report connection refused. No robotics source or phase was changed.

## 5. Evidence

Raw evidence is saved from actual command output with `*>&1 | Tee-Object -FilePath ...` and is never reconstructed or edited. `vault-m10-staged-network-live.txt` records:

```text
PASS real HTTP: both private handoff routes reject missing desktop authentication
PASS real T2 HUD + Chromium: exact selected current fields delivered once, native values verified; unselected field blank; denial wrote nothing; source ciphertext unchanged
PASS real containment: fixed readonly text fields, script/form-disabled iframe, CSP network probe denied, private display shield retained
PASS real read-back and clearing: changed field detected, all values cleared, ten-second timeout removed sandbox, lock acknowledged only after private display removal
PASS real restart/privacy: three encrypted claims persist, old delivery cannot resume, all private labels/values absent from database and backend-log bytes
```

The focused command and actual output were:

```powershell
.venv/Scripts/python.exe -m pytest -q -c backend/pyproject.toml backend/tests/test_vault.py backend/tests/test_vault_history.py backend/tests/test_vault_lifecycle.py backend/tests/test_vault_handoff.py
```

```text
143 passed in 89.88s (0:01:29)
Success: no issues found in 184 source files
```

The mypy line is from the separate `.venv/Scripts/mypy.exe backend --config-file backend/pyproject.toml` command. The mandatory command was `& scripts/test.ps1 *>&1 | Tee-Object -FilePath C:/Users/pc/OneDrive/Documents/Desktop/jarvis/docs/evidence/vault-m10-pipeline-final.txt` in the exact source export. Curated raw evidence includes `vault-m10-staged-backend.txt`, `vault-m10-staged-types.txt`, `vault-m10-staged-network-live.txt`, `vault-m10-robotics-abort-recheck.txt`, `vault-m10-pipeline-summary.txt` and `vault-m10-release-check.txt`. Full pipeline logs remain local and unedited because broad tests emit authentication diagnostics; the summary is directly filtered command output. Full raw source-verification output also remains local: its source/commit hashes triggered two high-entropy scanner candidates, so the committed check summary omits those identifiers and retains the actual counts. No raw evidence was edited.

The tested source export is `%LOCALAPPDATA%\JARVIS\test-runs\vault-m10-staged-1733fd607f094771bcd9246e8bc4f376`. Its disposable production runtime/screenshot is `vault-handoff-live-10d3001f87324267949e2ed531aefd1d` in the same test-runs directory. Pre-edit source copies and the existing-workspace patch are in `%LOCALAPPDATA%\JARVIS\development-backups\vault-m10-94d93b5ac3c3`.

## 6. Not done / limitations / known issues

- Only the three fixed private HUD fields are supported. Arbitrary schemas/selectors, remote or live local forms, source tabs, password/credential fields, uploads, submission, clipboard, exports and model/tool retrieval remain unavailable. The general M6 sandbox still excludes private values and retains its existing shield.
- Plans expire with their 120-second vault lease, are limited to ten per lease and never resume after restart. A maximum of 500 encrypted receipts is retained. There is no receipt deletion, history browser or capacity-recovery flow in this milestone.
- A durable receipt states **claimed before delivery**, not DOM success. Only the live HUD can verify its DOM. The server never stores a cached private response or claims that a browser field/application/server accepted data based on a delivery receipt.
- Clearing uses application lifecycle/timers. A frozen/crashed HUD can retain pixels; its durable display latch continues blocking generic capture/automation until cleared and acknowledged, or exact T4 abandoned-display recovery after all old windows are closed. Python/browser heap erasure cannot be guaranteed.
- Only one backend build may operate a vault. The added receipt table is compatible with formats 1–3; content/history/lifecycle formats and wrapped key are unchanged. This is not an external tamper-proof ledger or protection against a compromised same-user process/coordinated offline rollback.
- The shared workspace production build encountered an unrelated concurrent `PhoneControlPanel.tsx` TypeScript error. This milestone's exact staged export builds successfully. The full pipeline remains red on the unrelated robotics timeout and browser fixture checks described above; passing this milestone does not certify those behaviors.

## 7. Security and privacy notes

Every route requires the desktop bearer plus timed private capability/client/lease. Delivery requires a single-use T2 ConfirmationBroker ticket even with Turbo or a scoped trust grant. Plans bind destination slots, source IDs/ciphertext hashes and authenticated lifecycle state. Current heads and active archive state are checked again at execution and before releasing plaintext. Original encrypted entries are never modified.

Claims and blank-field snapshots commit before decryption/delivery. Their private metadata is encrypted with AES-GCM under the existing DPAPI-wrapped key and a separate authenticated domain binding vault ID, operation, plan and timestamp. Ordinary memory/FTS/command receipts/audit/broker arguments never receive private values or labels. At-most-once claims and one-use tickets prohibit replay; uncertain responses require fresh explicit action.

The iframe uses only fixed application markup, no user HTML/URL interpolation, scripts or form actions. It allows same-origin parent access for native DOM checks but omits sandbox script/form permissions; CSP denies connections, forms and resources. Values are set through native input properties on checked readonly text controls, never innerHTML or executable text. Generic screen/UI/browser/operator protections are unchanged and remain latched throughout the private display.

Runtime vault, secrets, screenshots and databases stay in LocalAppData outside OneDrive. DPAPI is Windows-account protection, not fresh OS authentication. No password-manager scraping, password-field automation, external dispatch or permission bypass is added.

## 8. Decisions and deviations

Used a fixed inert form inside the existing shielded HUD because the general form handoff persists mappings and before-values in ordinary storage. Routing private values through that subsystem would violate the vault boundary. This establishes actual selected-field writes and independent verification without weakening generic browser/capture guards. The source-version preview masks values in the same way as the existing exact reveal flow. Delivery failures consume their claim conservatively to prevent duplicate release.

An initial verifier failure was a Python async-generator assertion in test code; it was corrected before the passing staged acceptance. Missing return annotations in two test helpers were fixed before the final type check/pipeline. The final network probe uses the owned asset server on its ordinary non-privileged port, so a browser unsafe-port restriction cannot cause a false containment pass. Unrelated phone-control/Android/assistant/robotics work remains preserved.

## 9. Proposed next phase ("Approved to continue?")

Proposed milestone 11: authenticated private handoff receipt review in the HUD, clearly separating historical claims from current DOM verification. Ordinary development continuation is already authorized. Sensitive runtime confirmations and separate robotics phase gates remain mandatory; no additional blanket approval is requested.
