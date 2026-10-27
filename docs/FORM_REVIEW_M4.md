# Verified field mapping and local form review — milestone 4

## 1. Summary

Form Review inspects one form schema, proposes non-sensitive values from approved saved facts or exact document quotes, and saves an immutable local review sheet only after exact approval. It supports metadata inspection of the current isolated JARVIS browser page and bounded pasted form markup. Inspection ignores existing input values. It does not fill, attach files, upload, or submit.

Acceptance: field/value/source checks precede saving; private/protected controls are shielded; stale sources or browser schemas prevent saving; approved duplicate deliveries create one sheet; saved citations survive a real backend restart; and independent observation shows the source form's values and edit/autosave/submit counts unchanged. The subsystem ships with a Form Review HUD panel and integration tests.

## 2. Files changed

- `backend/forms/{schema,browser,models,review}.py`: field metadata, bounded parsing, strict mapping payloads, ephemeral inspections, source checks and immutable sheets.
- `backend/tools/builtin/forms.py`, registry, `backend/api/forms.py`, and app router: T0 inspection/source search and exact T2 local-save approval.
- Migration 9, document chunk IDs and wipe coverage: persisted review sheets and exact document-source references.
- ToolExecutor and the untrusted-output WebSocket hunk: previews and saved results containing source data retain taint/omission behavior.
- `backend/tests/conftest.py`: reset the failed-authentication test bucket between tests so route-authentication cases do not consume another test's rate-limit budget. Production authentication and within-test rate-limit checks are unchanged.
- `frontend/src/components/FormReviewPanel.tsx`, App navigation, tests and `scripts/verify_form_reviews.py`: real controls, review/deny, saved-source rechecks and independent acceptance.
- README and `API_AUTH_MATRIX.md`: usage, authentication and limitations. Unrelated desktop, companion and robotics changes are preserved.

## 3. How to run and verify

Rebuild (`npm --prefix frontend run build`) and restart JARVIS, or use `scripts/dev.ps1`. Open **MEMORY & FILES → Form Review**.

Choose form number 0–9. Paste one form's markup and select **Inspect pasted form**, or first open a page using the existing `browser_navigate` tool and select **Inspect current JARVIS browser form**. The browser option uses JARVIS's isolated profile, not arbitrary existing Chrome/Edge tabs. This milestone does not add a new URL navigation UI. Markup is parsed as data, never rendered or executed, and cleared from the panel after inspection.

Unambiguous name/language/education facts may be suggested from the corresponding approved memory category. Conflicting facts are left for selection. Use **Find sources** to search active saved facts and verified indexed documents; choose a source for each field and enter an exact part of its text. Alternatively, enter a non-sensitive manual value, clearly labeled as not independently verified.

Select **Preview local review sheet**, review proposed values/citations and required fields still unmapped, then approve or deny. Approval saves the local sheet only. A select option's label can map to its exact underlying value; plain numeric bounds, ISO dates and maximum lengths are checked. Private fields, attachments, radio/checkbox groups, consent/signature/declaration controls, custom patterns, disabled/read-only controls and unsupported structures require manual handling.

**Saved review sheets → Recheck saved sources** reports whether cited versions are still current. It preserves historical values and flags changed/expired/archived/missing sources instead of replacing them. A saved sheet is a schema snapshot, not permission or proof that a live website is ready to submit.

Reproduce the real acceptance from the repository root:

```powershell
.venv/Scripts/python.exe -u scripts/verify_form_reviews.py *>&1 | Tee-Object -FilePath docs/evidence/forms-m4-real-final.txt
```

This starts an owned loopback fixture, a fresh isolated backend, its real isolated browser and the production HUD. Harmless fixture probes independently observe the fixture's own values/counters; these probes are test code, not product recording. It saves a sourced sheet through the HUD, replays the approved delivery, changes only its own source fixtures, restarts its backend, and checks persistence/staleness. Cleanup terminates only the owned backend/browser helpers, checking process creation times before descendant cleanup. It never touches the user's real browser, forms, credentials or documents.

## 4. Tests

- **Unit / isolated integration:** five authenticated-route cases; parsed labels/options/constraints; existing values, textarea text, hidden inputs and scripts excluded; credential/CAPTCHA/payment/masked controls refused; private/custom/file controls blocked; exact quotes and source versions; stale/expired/unapproved/archived facts; document changes; ambiguous suggestions; inspection expiry; approval denial/tampering/replay; Turbo/scoped-grant non-bypass; sensitive-value/audit refusal; source-schema drift; kill switch and wipe coverage.
- **Real browser engine with intercepted fixture navigation:** actual Chromium DOM inspection and approval logic preserved source input values, triggered zero edit/submit events, and refused a changed schema or password control. This is not presented as a real external-site test.
- **Mocked frontend integration:** exact preview before saving, source-only payload fields, markup clearing, private controls unavailable, deny without save, honest browser-unavailable errors, safe text rendering and stale-source errors. App navigation reaches the actual panel.
- **Real integration / end-to-end:** authenticated loopback API, real isolated browser and production HUD; sourced name/language/course, one approved review despite replay, source-change reporting, new-process persistence, no automatic browser restart. Independent fixture probes observed unchanged field values and zero edit events, autosaves and form submissions. No HUD browser errors.
- **Manual verification:** visual inspection of the real approval HUD screenshot with proposed values, citations and unmapped private/consent controls. No external portal, credential-entry, accessibility certification or model-quality test is claimed.

The form suite contains **24 cases**, including parametrized authentication and protected-control cases. Privacy/masking additions and document/tool/WebSocket regressions passed **72 tests**; the subsequent form/personal/authentication run passed **62 tests**. The focused mocked HUD/navigation run passed **10 tests**. Ruff and mypy passed (**167 source files**), and the production build passed.

An independent export of the exact staged sources, outside OneDrive, passed **129 tests, 1 deselected** across forms, personal storage, documents, brain, tools, broker, WebSocket and authentication. The omitted case requires a real Ollama model and is not claimed by that isolated regression run. Its log records the imported staged-export module path.

The mandatory final `scripts/test.ps1` run passed **476 backend tests**, **64 frontend tests**, **54 isolated robotics unit tests**, Python 3.11.9 verification, the secret scan, Ruff, mypy, the frontend build, and the robotics R3.1 viewer acceptance. The pipeline still exits as failed because the separate robotics real-path mesh accuracy check reported `AssertionError: Expected step count 875, got 955`. No robotics code is included in this milestone's staged changes. The first full run also exposed shared failed-auth test state; the fixture isolation above fixed those cross-test 429 responses, and the complete backend rerun passed.

## 5. Evidence

Raw evidence is captured directly from real command output using `*>&1 | Tee-Object -FilePath ...` and is not reconstructed or edited.

```powershell
.venv/Scripts/python.exe -u -m pytest -q -c backend/pyproject.toml backend/tests/test_form_reviews.py backend/tests/test_document_ingestion.py backend/tests/test_tools.py backend/tests/test_confirmation.py backend/tests/test_websocket.py *>&1 | Tee-Object -FilePath docs/evidence/forms-m4-safety-tests.txt
& scripts/test.ps1 *>&1 | Tee-Object -FilePath docs/evidence/forms-m4-pipeline-final.txt
```

Actual output:

```text
22 passed in 6.36s
72 passed in 21.93s
62 passed in 14.49s
129 passed, 1 deselected in 54.43s
Tests  10 passed (10)
Success: no issues found in 167 source files
476 passed in 163.00s (0:02:43)
Tests  64 passed (64)
AssertionError: Expected step count 875, got 955
PASS real isolated browser: loaded owned loopback fixture; initial field values independently observed
PASS real HUD/broker: sourced name/language/course; exact approval saved one review; duplicate delivery unchanged
PASS real restart: saved review/citations retained; changed sources reported; stale browser not reopened
PASS independent source check: values unchanged; zero edit events, zero autosaves, zero form submissions; zero HUD browser errors
```

See `forms-m4-tests-2.txt`, `forms-m4-safety-tests.txt`, `forms-m4-auth-safety-final.txt`, `forms-m4-staged-tests.txt`, `forms-m4-hud-tests.txt`, `forms-m4-build.txt`, `forms-m4-lint-final.txt`, `forms-m4-types-final.txt`, `forms-m4-commit-scan-final.txt` and `forms-m4-real-final.txt`. Runtime/screenshot files remain in `%LOCALAPPDATA%\JARVIS\test-runs\forms-live-8d871c5e5fb84edc911bc98195393990`, outside OneDrive. Both raw full-pipeline traces remain local and unedited to avoid committing noisy unrelated robotics output.

The initial explicit staged-file scan found zero findings across 24 source/document files. The final scan also checked the staged evidence, finding zero candidates across 33 files. Three local session credentials were compared in memory with staged blobs, with zero matches; credential values were never printed. The scanner's own earlier verbose label triggered its keyword heuristic in a raw log; that unedited diagnostic log remains local, and the committed scan uses plain output labels.

## 6. Not done / limitations / known issues

- This is review-only assistance. Browser filling, copying values to the system clipboard, attachment selection, upload, submission, payment, authentication, JEE portal execution, arbitrary desktop forms and document question-answering are not implemented by this change. No external-action approval ticket is created because no external-action operation exists here.
- Current-browser inspection uses one already open JARVIS isolated browser page on its existing domain allowlist. It opens/navigates nothing itself. Unsupported/closed pages report unavailable. Iframes, shadow/custom controls, rich editors and protected password/OTP/payment/CAPTCHA/masked fields require manual handling.
- Pasted markup is a schema snapshot, not an HTML5 layout/validation engine or a live-page guarantee. No scripts, styles or custom patterns are run. External CSS masks/visibility cannot be evaluated in pasted mode. Only text, textarea, simple number/date and single-select values are supported for proposals.
- Limits: 32,000 markup characters, one selected form numbered 0–9, 30 controls, 40 options per supported select, 250 characters per value, 20 mappings and five document sources per sheet. Inspections expire after five minutes and are bounded to 20 in memory. Restart invalidates pending inspections. The list returns the latest 30 review summaries.
- Source matching verifies an exact quoted substring and a saved version/hash; it does not establish the truth of personal claims or official eligibility. Source checks are point-in-time snapshots, not file/page locks. Recheck before future use. Saved browser sheets remain historical snapshots after restart; no live approval is implied.
- Review sheets and their source quotes use ordinary local SQLite, not encryption. Recognizable sensitive data and private fields are refused, but pattern recognition is not exhaustive. Do not paste secrets into labels or proposed values. The vault remains unavailable. Field values and hidden tokens are ignored during inspection; menu option values are needed for select mapping and screened for recognizable secrets.
- Sheets are immutable; editing/archiving/deleting individual sheets and a native file/form picker are not implemented. Existing “everything” wipe includes these records/revisions; its permission design is unchanged. No new third-party dependency or integration was installed.
- The full project pipeline remains red on the robotics step-count assertion described above. Passing form-specific and backend/frontend checks do not certify that separate robotics behavior.

## 7. Security and privacy notes

All five new route/method combinations inherit authenticated session, strict Host/Origin and JSON enforcement, are documented in `API_AUTH_MATRIX.md`, and have automated unauthorized-request tests. Saving always uses the exact T2 ConfirmationBroker, including in Turbo or with a scoped grant. Durable task/approval receipts suppress duplicate saves. The service rechecks the live browser schema, active memory version or original document hash and exact quote before storing. Creates record a null preimage in the same SQLite transaction; stop/failure rolls back.

Private identity/contact fields, file controls and consent remain manual; password/credential pages, sensitive metadata, masked controls and unsupported embedded/custom forms are rejected or blocked. Existing input values, selected/checked states and textarea contents are not read by the inspector. Supplied markup is handled only by a bounded parser and never injected into the HUD. UI labels/excerpts render as plain React text. No model text becomes executable JavaScript, shell code, a browser locator for writing, or a submission.

Tool audits redact supplied markup, source queries and mappings. Source-bearing tool outputs, previews and dry-runs retain untrusted flags/taint, and the existing history boundary omits their content from later model context. Workspace values are not automatically shared with inference. Runtime databases, browser profile, secrets, screenshots and fixtures stay in local AppData. Source snapshot: `%LOCALAPPDATA%\JARVIS\development-backups\forms-m4-20261026-190327`.

## 8. Decisions and deviations

Reused the isolated browser, memory/document catalog, broker, audit, receipts, SQLite and HUD. Used deterministic unique-category suggestions and exact user-selected quotes rather than inferred personal data. Kept source validation distinct from factual/eligibility verification. Stored immutable local review sheets instead of introducing an external fill/submit path. Preserved master prompts and unrelated working-tree changes, including concurrent companion work. No robotics phase was advanced.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already authorized. The next focused milestone can improve review-sheet corrections and controlled data handoff, with a concrete design before adding browser writes. Vault entry/retrieval, private-field handling, uploads and real external submissions keep their separate permission boundaries; robotics gates are unchanged.
