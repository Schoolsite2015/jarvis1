# Controlled local sandbox handoff — milestone 6

## 1. Summary

A saved review can be matched to a freshly inspected local form, then handed to a separate static browser copy after exact T2 approval. This milestone performs real Chromium field writes and read-back verification in that contained copy. It is a local rehearsal: the source browser tab remains untouched, and no live website is filled or submitted.

Page input events can trigger scripts and autosaves. The containment design therefore fetches one explicitly previewed literal loopback URL, without cookies or redirects, and serves those real HTML bytes into a fresh, non-persistent browser context. JavaScript and service workers are disabled, CSP forbids resources/forms/scripts, and every further browser request is denied. The backend remains loopback-authenticated. No remote handoff or new integration is enabled.

Acceptance: exact target/value/source approval, fresh target/review/source checks, snapshots committed before writes, an independent native-value read after each write, durable at-most-once claims/receipts, bounded failure/stop, honest restart state, matching HUD controls and real fixture evidence showing zero source-tab edits/autosaves/submissions.

## 2. Files changed

- `backend/forms/handoff.py`, `sandbox.py`: strict matching, expiring plans, broker previews, durable claims, bounded static fetch/context, snapshots, writes, read-back, history, stop and cleanup reporting.
- `backend/api/forms.py`, form tools and registry: five authenticated route/method combinations, T0 preparation/history/stop and exact T2 apply. Source-bearing tools retain untrusted/tainted flags and audit redaction.
- `backend/storage/migrations.py`, `memories.py`: additive migration 11; full-data wipe first confirms sandbox stop, clears in-memory plans/inspections, and removes handoffs plus command receipts.
- `frontend/src/components/FormHandoffPanel.tsx`, `FormReviewPanel.tsx`: matching, selected fields, exact approve/deny, immediate stop, history and live read-back.
- Backend/browser and mocked HUD tests; existing migration test now tolerates later additive migrations. The review-panel test mocks its separately tested nested handoff panel.
- `scripts/verify_form_reviews.py --handoff`, README, authentication matrix and raw evidence. Unrelated desktop, Android, companion, receptionist, voice and robotics changes are excluded from this milestone's commit.

## 3. How to run and verify

Rebuild/restart JARVIS. Use the existing isolated-browser `browser_navigate` tool to open a harmless local static form at `http://127.0.0.1:<port>/path`, then open **Memory & Files → Form Review**, select a saved review and choose **Match current local target** under **Local sandbox handoff**. The target form number is 0–9.

Matching requires one unique target with the same label, type, name and DOM ID as each saved field. It verifies selected source versions/quotes and target constraints. Stale, ambiguous or incompatible mappings are excluded rather than guessed. Select the desired fields, choose **Preview sandbox handoff**, review the exact URL, values, source text and unmapped required fields, then approve or deny. The preview explains the separate static context and closure of the previous sandbox. Approval never covers the source tab, remote domains, uploads, authentication or submission.

The HUD reports `verified_in_sandbox` only after actual writes and final read-back. **Recheck sandbox values** reads the current sandbox again and distinguishes changed/unavailable values from historical success. **Stop sandbox handoff** remains available while a request is running. Global stop is checked during browser/network waits and between steps. A close that cannot be confirmed is reported; another sandbox is not silently created. Historical results and pre-write snapshots survive restart, while live sandbox state reports `sandbox_unavailable` without automatic reopening.

Reproduce the owned real acceptance from the repository root:

```powershell
npm --prefix frontend run build
.venv/Scripts/python.exe -u scripts/verify_form_reviews.py --handoff *>&1 | Tee-Object -FilePath docs/evidence/forms-m6-real-hud.txt
```

The verifier uses its own loopback server, browser, backend, harmless profile/document fixtures and production HUD. It performs denial/approval/replay, checks live values through a fresh read, independently inspects SQLite pre-write snapshots and original review bytes, observes the fixture's own input/network counters, and restarts its backend. Runtime data/screenshots stay in LocalAppData. Cleanup targets only owned backend/browser processes using creation-time checks. No user account, document, credential, external website or real message is used.

## 4. Tests

- **Unit / isolated integration:** five authenticated route/matrix cases, nine rejected URL shapes, exact broker under Turbo/scoped trust, denied/tampered selections, API replay, bounded/expired/tainted plans, full-data wipe, uncertain durable claims and unconfirmed close refusal.
- **Real Chromium with an owned HTTP fixture:** snapshots precede each write; actual name/select/course values verified; source DOM/counters unchanged; page JavaScript absent in sandbox; source cookies absent from the one backend fetch; sandbox fetch and native submit attempts blocked. Changing a sandbox value makes live verification report `changed`.
- **Failure coverage:** source-tab drift, changed saved fact/review, changed fetched schema/password fields, redirects, oversized/compressed HTML, recognizable sensitive current values, partial write failure, kill, stop and cancellation. Failed/interrupted operations retain honest status and never replay writes.
- **Mocked frontend integration:** exact selected-field preview and deny, one apply despite double-click, verified results, honest abort/unavailable target, historical restart state and stop while apply is pending. Review/navigation regressions remain included.
- **Real integration / end-to-end:** production HUD, authenticated HTTP, actual isolated Chromium sandbox and SQLite; denial fetched nothing, approval/replay produced one operation, separate live read verified two fields, snapshots/original bytes checked independently, one extra HTML GET and zero source edits/autosaves/submissions. Restart preserves results and does not reopen/fetch a target on replay.
- **Manual visual check:** the real handoff approval and result HUD screenshots were inspected. No external-site execution, accessibility certification, model-quality or eligibility verification is claimed.

The handoff suite contains **32 cases**, including parameterized authentication, rejected URLs and fetched-target failures. The initial safety runs passed 92 tests, then 93 after additional stop/cleanup coverage. The focused HUD/navigation run passed 18 tests and the production build passed. A subsequent six-case fetched-target run covered redirects, compressed/oversized HTML, changed metadata, password fields and sensitive current values.

An independent export of the exact staged source, excluding unrelated working-tree changes and stored outside OneDrive, passed **175 backend regression tests, 1 deselected**, **18 mocked HUD/navigation tests**, Ruff, mypy (**171 source files**) and a production build. The omitted case requires a real Ollama model; this run does not claim model acceptance. Its raw log records the imported staged module path. The staged production HUD/backend/browser also passed the complete real handoff/restart acceptance.

The mandatory shared-workspace `scripts/test.ps1` run passed Python 3.11.9 verification, baseline security scan, Ruff, mypy (**183 files**), **565 backend tests**, **79 frontend tests**, production build/token hygiene and **54 isolated robotics unit tests**. It remains red on the separate robotics mesh-count and viewer checks described below. The compressed-response case was added after that pipeline's collection and passed in the focused and exact staged runs. No robotics source is included in this milestone's commit.

## 5. Evidence

Raw command output is saved directly using `*>&1 | Tee-Object -FilePath ...`, never reconstructed or edited.

```powershell
.venv/Scripts/python.exe -u -m pytest -q -c backend/pyproject.toml backend/tests/test_form_handoffs.py backend/tests/test_form_revisions.py backend/tests/test_form_reviews.py backend/tests/test_personal_center.py backend/tests/test_wipe.py *>&1 | Tee-Object -FilePath docs/evidence/forms-m6-safety-final.txt
& scripts/test.ps1 *>&1 | Tee-Object -FilePath docs/evidence/forms-m6-pipeline.txt
```

Actual output:

```text
93 passed, 1 warning in 72.72s (0:01:12)
Tests  18 passed (18)
175 passed, 1 deselected in 100.29s (0:01:40)
Success: no issues found in 171 source files
565 passed, 1 warning in 206.94s (0:03:26)
Tests  79 passed (79)
AssertionError: Expected step count 860, got 930
PASS real handoff HUD/broker: exact local target and values reviewed; denial fetched nothing; approval and replay produced one sandbox operation
PASS real handoff verification: selected values read back from sandbox; pre-write SQLite snapshot retained; original review bytes and source inputs unchanged
PASS independent fixture network: one approved additional HTML GET; zero autosaves, zero submissions; no source-tab edits
PASS real handoff restart: result and snapshot persisted; sandbox unavailable honestly reported; replay did not reopen or fetch target
```

See `forms-m6-safety-final.txt`, `forms-m6-body-limit-tests.txt`, `forms-m6-hud-tests.txt`, `forms-m6-build-final.txt`, `forms-m6-real-hud.txt`, `forms-m6-lint-release.txt`, `forms-m6-types-release.txt`, `forms-m6-staged-tests.txt`, `forms-m6-staged-hud.txt`, `forms-m6-staged-build.txt`, `forms-m6-staged-lint.txt` and `forms-m6-staged-types.txt`. The final real evidence is `forms-m6-staged-real.txt`; security output is `forms-m6-security-initial.txt` and `forms-m6-commit-scan.txt`.

The staged source export is `%LOCALAPPDATA%\JARVIS\test-runs\forms-m6-staged-60d4c4a7290f43828943b68fc4812f7b`; it used the existing installed frontend dependencies without installing software. Its final real runtime/screenshots are `%LOCALAPPDATA%\JARVIS\test-runs\forms-handoff-0989163b775949bcbd548f28a3158f93`. The first workspace real runtime is `forms-handoff-066b2b050bd84800b52b4b6fe4e8a3d5`; the pre-change source snapshot is `%LOCALAPPDATA%\JARVIS\development-backups\forms-m6-1577252ea0df`. Full-pipeline/failed diagnostic logs remain local and unedited, outside the curated committed evidence.

## 6. Not done / limitations / known issues

- This is a **separate static local copy**, not a fill of the current tab or a live portal. It requires an existing JARVIS isolated browser page and a query-free, credential-free literal `http://127.0.0.1` URL on port 1024–65535. `localhost`, other addresses/schemes, fragments, redirects and compressed responses are refused. Only uncompressed UTF-8 HTML up to 256 KiB is supported.
- JavaScript-driven forms, external resources/CSS, private fields, file controls, consent, credentials, CAPTCHA, custom patterns, uploads, remote effects and submission remain manual/unavailable. A schema changed by blocking external CSS/resources is refused. DOM value verification is not application-model, server-save, HTML5 validity or eligibility verification.
- Matching is strict and requires one unique metadata match; there is no fuzzy remapping or arbitrary selector/code input. Limits: 10 five-minute plans, one active operation/retained sandbox, 20 selected non-sensitive mappings, five source documents and the existing 30-control/250-character constraints. Recent history returns 20 summaries. A new approved operation closes the previous owned sandbox.
- Before-values are read only from selected non-sensitive controls in the new sandbox, never from source-tab inputs. Full fetched HTML is transient in memory and may contain other source markup; it is not indexed, logged, persisted or sent to a model. Only the selected checked before-values, mappings and operation result enter ordinary local SQLite. The encrypted vault remains unavailable.
- Snapshots preserve pre-write sandbox values; abort closes the disposable context instead of writing a rollback into the original page. Cleanup failure reports unavailable rather than claiming closure. Full-data wipe refuses to begin if sandbox stop cannot be confirmed. Already claimed operations with uncertain outcomes never auto-retry; prepare a fresh plan only after inspection.
- Source checks and read-back are point-in-time. Restart closes the owned browser via process lifecycle; persisted historical success is distinct from a current live sandbox. There is no resume, release-network, submit, export, screenshot-capture API or individual history deletion operation.
- The full shared-workspace pipeline is not green: robotics mesh accuracy reported `Expected step count 860, got 930`; the R3.1 viewer failed with `Page.wait_for_function: Timeout 20000ms exceeded`. Passing handoff checks do not certify that separate robotics behavior; no robotics phase or fix is claimed here.

## 7. Security and privacy notes

All five new route/method combinations inherit authenticated session and strict Host/Origin/JSON enforcement, with matrix entries and unauthorized-request tests. Apply always requires an exact single-use broker ticket, including Turbo, scoped grants and model tool execution. Approved API deliveries use durable receipts; the service also claims a unique operation ID transactionally, verifies the review digest under that claim, and refuses changed selections or uncertain replay across every tool entry point.

Plans bind the reviewed sources and target page identity/URL/schema. Sources and the source tab are checked again before completion. A pre-write snapshot is committed before any field setter; each setter is followed by a separate native browser-value read and final verification. Private/protected metadata and recognizable sensitive before-values abort before snapshot/write. Tool inputs are audit-redacted and source-bearing previews/results remain untrusted/tainted under the existing model-history omission boundary.

The backend fetch uses no cookies, HTTP auth, environment proxies or redirects. A fresh non-persistent context inherits no source cookies or storage. Scripts/service workers are disabled; CSP blocks resources, scripts and forms, and request interception denies subsequent browser network. The static HTML is real fetched content, not synthetic production data. Runtime database/profile/secrets/screenshots remain outside OneDrive. No new package, cloud service, elevated process or blanket permission bypass is introduced.

The explicit source scan found zero candidates in 17 staged source/document files. The final release scan also covered evidence: zero candidates in 31 staged files, with seven local runtime credentials compared in memory against staged blobs and zero matches. Credential values were never printed. All 14 changed Python/React sources matched the exact staged export used for the passing tests and real acceptance. Selective scope checks excluded unrelated registry/API-matrix hunks and other shared-workspace work.

## 8. Decisions and deviations

Contained the first handoff in a script-disabled local copy because ordinary field events can autosave or submit data. This establishes actual generic field-writing, post-condition and at-most-once behavior without authorizing external effects. Retained exact metadata matching and explicit selection instead of model-generated selectors or inferred values. Reused the broker, audit, source library, SQLite, command receipts and existing isolated browser. Full-data wipe now also removes receipt copies and stops/clears the new subsystem. No robotics phase was advanced and unrelated changes are preserved.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already authorized. Next: an encrypted, explicitly user-entered private-vault foundation with scoped retrieval and matching HUD controls. Real private-data use and external actions retain their exact runtime approvals; remote/live-form handoff and robotics gates remain separate.
