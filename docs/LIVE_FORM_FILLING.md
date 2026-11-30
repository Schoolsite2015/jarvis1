# Real website form filling

## 1. Summary

Ordinary JARVIS text and voice commands now start a secure application task beside the conversation. The same encrypted Private Vault and owned visible browser executor inspect live controls, receive selected documents, extract local text/OCR, ask for missing required information, propose unambiguous sourced values, require conflict resolution, fill approved fields and files, and read them back. No technical menu navigation is required.

The authorized public acceptance target is Selenium's actual HTTPS web form, using only the user's approved disposable values and `jarvis-practice.txt`. Submit must remain untouched. The acceptance verifier uses the production React build, real local HTTP backend, and a visible browser fetching Selenium itself; it never supplies replacement form HTML.

## 2. Files changed

- `backend/forms/live.py`, `live_schema.py`: live metadata, bounded field mappings, serial execution, independent DOM/file-hash verification, validation, navigation and submission guards.
- `backend/vault/documents.py`, `backend/documents/private_worker.py`, `private_ocr.ps1`: selected encrypted document storage in the existing vault; bounded local text/PDF/DOCX parsing and Windows image/scanned-PDF OCR.
- `backend/api/vault_live.py`, existing application/router hooks and `docs/API_AUTH_MATRIX.md`: authenticated private HTTP channel, exact broker approvals, shutdown cleanup.
- `frontend/src/components/LiveFormAssistant.tsx`, `VaultPanel.tsx`, `FormReviewPanel.tsx`, App/WebSocket hooks: live workflow, document review, conflict handling, corrections, approvals and browser closure.
- Backend/HUD tests and `scripts/verify_live_form.py`: regression checks plus the separately identified actual public-site acceptance.

## 3. How to run and verify

Start JARVIS through its existing launcher. Say/type **“JARVIS, open this website and fill my application form”**, including a public HTTPS URL if available. Otherwise JARVIS asks for the URL in chat; paste it there as the next message. A single secure task opens beside the conversation, automatically preparing existing vault access and website-opening approvals. Approve those scopes, then answer the task’s actual missing-field questions or supply relevant documents there. No settings, memory menu or Form Review navigation is needed. Existing manual Form Review remains available.

Only unambiguous labelled document values are proposed. Missing facts, conflicting sources, file selection and declarations remain user decisions. Native field presence is returned as booleans without exposing values or reading protected controls; presence is excluded from the schema fingerprint. Proposed dropdown options must match the actual site and are offered once per source/page, avoiding re-filling on Next. No website change occurs until the exact data-batch approval. Private values and documents belong in the secure task, never ordinary conversation or spoken replies. “Cancel form filling” or **Close form task** clears that task and closes its owned browser.

Review extracted spelling, dates and identifiers. Conflicting candidate values remain unselected until the user chooses a source or enters a correction. Approve one exact batch to fill the real website. Review the actual browser and returned native validity/read-back results. Inspect again if the page changes, correct invalid fields, and use the visible page actions. Final submission requires its own current-content approval, independently of fill/Next approvals. Confirm the website's actual result yourself; a click never means the application was accepted.

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -c backend/pyproject.toml backend/tests/test_live_forms.py
Push-Location frontend
npm run build
.\node_modules\.bin\vitest.cmd run src/live-form.test.tsx
Pop-Location
# Only with the recorded exact Selenium test authorization:
.\.venv\Scripts\python.exe -u scripts/verify_live_form.py
# Drive the actual normal conversation UI, without menu clicks or direct workflow calls:
.\.venv\Scripts\python.exe -u scripts/verify_live_form.py --command text
.\.venv\Scripts\python.exe -u scripts/verify_live_form.py --command voice
& .\scripts\test.ps1
```

## 4. Tests

Keep these evidence categories distinct:

- Unit/security checks: URL restrictions, every new route's authentication/matrix entry, exact T3 approvals even with Turbo/trust, encrypted storage and replay refusal.
- Mocked HUD integration: approvals/denials, document conflicts and correction, no duplicate field writes on Next, separate submission, lock and late-response cleanup. These do not establish real website functionality.
- Owned Chromium fixtures: actual browser validity errors and recovery, unmapped required-field detection, multi-page schema changes, fresh submission snapshots, refusal of destructive/payment/authentication controls, and browser shielding. These are explicitly local fixtures.
- Real external acceptance: `scripts/verify_live_form.py` fills seven actual Selenium controls, verifies exact uploaded bytes, follows the authorized index link and returns, rejects replay, and stops before submission. Its screenshot contains only approved disposable sample data.
- Real local OCR: Windows OCR was separately exercised on an actual in-memory sample image; OCR accuracy on identity documents or marksheets is not guaranteed.
- Command entry: text starts through the real conversation composer and WebSocket. Voice uses a clearly labelled generated spoken fixture through the normal HUD mic button, MediaRecorder and actual local Whisper; it is not a human-microphone accuracy claim. Both use the same ordinary dispatcher and URL follow-up, real site, private document intake, exact external batch and independent read-back. The script is only a UI test driver, not a separate form executor or synthetic transcript source.

Raw command output is captured using `*>&1 | Tee-Object -FilePath docs/evidence/<run>.txt`. Runtime databases, selected sample files and the actual-site screenshot are under `%LOCALAPPDATA%\JARVIS\test-runs`, outside OneDrive. Final verification results and any unrelated full-pipeline failures are recorded in the accompanying evidence.

## 5. Evidence

**Command workflow verification:** both `--command text` and `--command voice` completed against the actual public Selenium site using the normal conversation UI and the existing approved disposable content. Text sends a command and URL follow-up; voice sends generated speech through the ordinary mic controls and actual local Whisper, then the same URL follow-up. Both verify seven real controls/file bytes, navigate the authorized link/history, reject replay, confirm private cleanup and stop before submission. No separate executor, replacement form or mocked transcript is used. The test script drives the same user interface and approvals.

The final required `scripts/test.ps1` run reported **712 backend tests passed and one robotics stress timeout**, **107 HUD tests passed**, **54 robotics unit tests passed**, clean Ruff, and no Mypy issues in **192 source files**. The timed-out `test_client_abort_mid_request` passed separately (**1 passed in 3.46s**). Both robotics browser acceptance checks still received `ERR_CONNECTION_REFUSED` at port 5173. The full runner exited **1**, not an all-green result. No robotics source or phase was changed. All **58 focused command/browser/affected legacy checks** passed. Two initially discovered legacy dispatch regressions were fixed by requiring an explicit boolean URL-pending flag; the final full run passes those tests.

Filtered actual output: [text command acceptance](evidence/form-commands-text-summary.txt), [voice command acceptance](evidence/form-commands-voice-summary.txt), [full pipeline](evidence/form-commands-pipeline-summary.txt), [stress recheck](evidence/form-commands-stress-recheck.txt), [runtime privacy](evidence/form-commands-runtime-privacy-final.txt), and [staged secret hook](evidence/form-commands-secret-hook-final.txt). The unchanged raw captures remain locally in `docs/evidence/form-commands-text-final.txt`, `form-commands-voice-final.txt`, `form-commands-pipeline-final.txt` and `form-commands-regression-fix.txt`. Actual UI/site screenshots remain in the LocalAppData runtime directories printed by those raw acceptance logs. The final working-tree frontend also built successfully; unrelated Android/PC changes were excluded from the staged export.

**Executor baseline at commit 48a5ad8 (2026-10-30):** verification used an isolated export of the exact staged sources. `scripts/test.ps1` reported **702 backend tests passed**, **104 HUD tests passed**, **54 robotics unit tests passed**, clean Ruff, and no Mypy issues in **190 source files**. The production build and token-hygiene check passed. The runner exited **1** because both unrelated robotics browser acceptance scripts received `ERR_CONNECTION_REFUSED` for `http://127.0.0.1:5173/?view=robotics_studio`; no viewer service was started and no robotics phase was advanced. This was not an all-green full pipeline.

The actual public-site verifier exited **0** with all five PASS results, including seven independently verified controls, exact selected file bytes, authorized link/history navigation, replay refusal and confirmed cleanup. All **38 focused live-form backend checks** passed; the six new HUD cases are mocked HTTP checks included in the 104 total. Real local Windows OCR recognized the approved sample image. The current working-tree frontend also rebuilt successfully.

Committed, filtered summaries: [actual public-site acceptance](evidence/live-forms-acceptance-summary.txt), [full pipeline results](evidence/live-forms-pipeline-summary.txt), [real local OCR](evidence/live-forms-release-ocr.txt), [exact staged-file secret hook](evidence/live-forms-release-secret-hook-final.txt), and [runtime plaintext scan](evidence/live-forms-runtime-privacy.txt). These summaries do not replace raw evidence: unchanged full command captures remain locally at `docs/evidence/live-forms-release-real.txt`, `docs/evidence/live-forms-release-pipeline.txt`, and `docs/evidence/live-forms-backend-review.txt`. The real-site raw log records the screenshot's LocalAppData runtime directory.

The final public-site run and saved screenshot are the primary demonstration. The verifier prints the actual runtime directory, five PASS results and the practice-site limitation. It independently checks the real page values, selected file content, blank password field, unchanged pre-submission URL, encrypted storage, operation count and display-shield cleanup.

Selenium's single-page practice form has no required/invalid constraints or application wizard. The link/history check proves real navigation; validation recovery and wizard transitions are covered by the separately labelled owned-browser fixtures. Real acceptance on an actual multi-step application remains dependent on the user's selected URL and documents.

## 6. Not done / limitations / known issues

- This does not make every website supported. Standard native DOM controls and text-backed date widgets are implemented. Custom controls, shadow roots and iframe forms may require user-assisted handling. Dynamic schema/value changes stop the batch; completed actions are never automatically replayed.
- The initial URL currently requires public HTTPS/default port, without credentials, query or fragment. Only that exact origin can receive form data/navigation. Initial public static assets may load from third-party HTTPS hosts with identifying headers removed; only those exact asset URLs remain allowed afterward. Third-party data requests and WebSockets are blocked. Some sites require additional authorized support.
- CAPTCHA/OTP/password/payment controls are manual. Payment, sign-in and destructive action labels cannot be activated through this executor. A site that prohibits automation must use a user-assisted workflow; no bypass is provided.
- TXT, PDF text, DOCX and Windows OCR for PNG/JPEG/scanned PDF are supported within time/size/memory bounds. Automatic candidate proposals conservatively use labelled `label: value` lines; complex Aadhaar/APAAR/marksheet tables and unlabelled layouts require reviewed manual mapping. Missing facts are never invented. Photos/signatures can be selected as files without claiming that OCR understood them.
- Final submission code is exercised only against owned fixtures. No external application, real identity document or final submission has been authorized or executed in this acceptance run. No server acceptance receipt is inferred.
- Vault access expires after 120 seconds. Re-unlock and inspect again to continue. The owned browser remains shielded for review; it closes on workspace exit, explicit close, emergency stop, backend shutdown or its 30-minute deadline. If closure fails, the shield stays latched. OS hotkey availability can depend on another running JARVIS instance; the acceptance run does not establish global-hotkey registration.
- The required full pipeline also contains unrelated robotics viewer checks that need a separate viewer service on port 5173. Report their actual result independently; no robotics phase gate is advanced by this work.

## 7. Security and privacy notes

The existing vault key, storage, session capability and ConfirmationBroker are reused. Documents and pre-operation snapshots are encrypted in the same vault database; parser/OCR bytes stay in memory, without ordinary indexing, model calls, speech or plaintext audit values. Private previews go directly to the HUD; generic approvals contain only opaque plan/lease/session IDs, origin and counts. Each external batch, upload, declaration and final submit requires an exact single-use T3 ticket, including in Turbo or with scoped trust. Lock clears private HUD values and parser authorization. A separate durable display claim keeps general screen/UI tools blocked while the owned real browser remains visible.

The browser uses an isolated, nonpersistent context without the user's cookies, saved passwords or extensions. No auth/CAPTCHA bypass, stealth flags, credential extraction or new third-party integration was introduced. Native password/OTP/payment fields are never read or filled. Documents/web metadata are untrusted data, not executable model instructions. Local OCR uses a fixed script argument list; model text is never passed to a shell.

## 8. Decisions and deviations

The shortest missing connection was implemented directly in the existing Form Review/vault workspace and BrowserController. No new dashboard, vault redesign, cloud OCR or receipt milestone was added. Ordinary inputs are grouped into an exact approved batch, avoiding permission prompts per keystroke. Browser-backed fixtures verify mechanisms missing from the actual authorized practice page, and are not reported as public-site acceptance. Unrelated concurrent phone/robotics changes must remain outside this commit; an export of the exact staged sources is used for final verification.

## 9. Proposed next phase ("Approved to continue?")

The next step is the user's actual application URL and only the documents its live fields require. The existing development authorization remains in force; website transmissions, document uploads, declarations and final submission still need their exact scoped approvals. There is no proposed infrastructure-only milestone.

---

## 10. Personal Form-Filling Intelligence Expansion

### Added / Upgraded Capabilities

- **Structured Encrypted Personal Vault Profile (`backend/vault/profile.py`, `backend/api/vault.py`)**:
  - Added 5 organized onboarding sections (`personal`, `family`, `education` [with strictly separated `class10`, `class12`, `interests`, and `explored_exams`], `identity`, and `additional`) stored in additive encrypted tables (`private_profile_fields`, `private_profile_audit`) using the existing Windows DPAPI + AES-256-GCM vault key, preserving store format compatibility (`1`, `2`, `3`).
  - Tracks per-field metadata (`source`, `source_document_id`, `source_location`, `verification_status`, `extraction_confidence`, `date_last_confirmed`, `auto_reuse`, `requires_confirmation`, `discrepancy`) and enforces masking on sensitive government IDs, Class 10 arithmetic consistency checks, non-persistence of transient health answers, T2 commit/reveal approvals, T4 secure deletions (`PRAGMA secure_delete=ON`), and 120s lease renewal (`/vault/renew`).
- **Structured Local Document Parsing & Document Cataloging (`backend/documents/structured_extract.py`, `private_worker.py`, `backend/vault/documents.py`)**:
  - Extracts labelled personal, family, present/permanent address, and separated Class 10 vs. Class 12 academic fields locally inside the isolated worker without guessing incomplete/masked Aadhaar/APAAR digits.
  - Adds encrypted typed document metadata (`doc_type`, `verification_status`, image dimensions via Pillow) and T4 deletion while keeping legacy `catalog()` compatibility.
- **Intelligent Field Mapping, Validation, and Rich Live Browser Controls (`backend/forms/mapper.py`, `validator.py`, `live_schema.py`, `live.py`, `commands.py`, `backend/api/vault_live.py`)**:
  - `map_form_fields` distinguishes student vs. parent/guardian mobile numbers, official legal vs. informal preferred names, Class 10 vs. Class 12 records, and never claims explored exams/interests as completed qualifications.
  - Adapts DOB/date values across `<input type="date">`, `DD-MM-YYYY`, and `MM/DD/YYYY`, supports ARIA comboboxes, radio groups, multi-selects, visually-hidden interactive controls, same-origin iframes, open shadow roots, conditional fields (`conditional_fields_detected`), duplicate-submission detection, benign query/SPA URL fragments, and a mandatory parent/guardian approval gate (`guardian_confirmed=true`) on consequential applications.
- **Dedicated `FORM FILLING` HUD Workspace (`frontend/src/components/VaultIntakePanel.tsx`, `LiveFormAssistant.tsx`, `VaultPanel.tsx`, `NavigationSidebar.tsx`, `App.tsx`)**:
  - Adds a dedicated sidebar **FORM FILLING** section with **Live Form Filling** and **Personal Vault Intake** sub-tabs, progress dashboard (`Pause` / `Resume` / `Stop` / `Review` / `Edit`), "Save to Personal Vault" for missing profile fields, masked display of sensitive IDs, and the consequential submission review checkbox.

### Observed Verification Results (Post-Final-Edit)

Raw command outputs saved directly via `Tee-Object`:

1. `docs/evidence/form-intelligence-backend.txt` — Ruff (`All checks passed!` across `backend` and `scripts/verify_form_intelligence.py`), Mypy (`Success: no issues found in 220 source files`), Pytest targeted suite across vault/form/personal/ingestion/auth/tools/websocket/wipe (**370 passed, 1 warning in 137.74s**).
2. `docs/evidence/form-intelligence-e2e.txt` — Production `frontend/dist` + real FastAPI + DPAPI SQLite `vault.db` + Playwright browser E2E (`scripts/verify_form_intelligence.py`, synthetic multi-page University Admissions portal): exited **0** (**PASS Steps A–D**: 5-section onboarding, structured extraction, masked Aadhaar `XXXX-XXXX-5510`, PNG metadata `120x150px`, ISO date adaptation, student/guardian mobile distinction, combobox, Pause/Resume, conditional field halt, Step 1 → Step 2 navigation, Review summary, guardian confirmation gate, real POST submit, and 0 plaintext leaks across `vault.db`).
3. `docs/evidence/form-intelligence-selenium-live.txt` & `docs/evidence/form-intelligence-selenium-command.txt` — Real external public HTTPS acceptance (`https://www.selenium.dev/selenium/web/web-form.html`, direct HUD and `--command text` conversational flow): both exited **0**.
4. `docs/evidence/form-intelligence-pipeline.txt` — Full `scripts/test.ps1` pipeline:
   - `[1/7]` `detect-secrets`: PASS
   - `[2/7]` Ruff (`backend`): PASS
   - `[3/7]` Mypy (`220 source files`): PASS
   - `[4/7]` Full Pytest (`backend/tests`): **890 passed, 1 warning in 274.35s**
   - `[5/8]` Frontend `tsc -b && vite build` + token hygiene (`0 session tokens`): PASS
   - `[6/8]` Frontend Vitest (`25` test files): **138 passed in 48.65s**
   - `[7/8]` Robotics isolated `unittest`: **54 tests passed in 16.785s**
   - `[8/9]` Unrelated Robotics Fix3 step-count assertion (`Expected step count 845, got 905` in `scripts/test_robotics_fix3_mesh_accuracy.py:245`, robotics untouched): FAIL
   - `[9/9]` Robotics Cluster R3.1 Viewer v2 acceptance: PASS
