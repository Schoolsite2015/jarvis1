# Real website form filling

## 1. Summary

The Form Review workspace now connects the existing encrypted Private Vault to an owned, visible Chromium browser. This is a real website executor. It inspects live controls, receives selected documents, extracts local text/OCR, lets the user resolve conflicting candidates, fills approved fields and files, reads them back, and offers separate page-navigation and final-submission actions.

The authorized public acceptance target is Selenium's actual HTTPS web form, using only the user's approved disposable values and `jarvis-practice.txt`. Submit must remain untouched. The acceptance verifier uses the production React build, real local HTTP backend, and a visible browser fetching Selenium itself; it never supplies replacement form HTML.

## 2. Files changed

- `backend/forms/live.py`, `live_schema.py`: live metadata, bounded field mappings, serial execution, independent DOM/file-hash verification, validation, navigation and submission guards.
- `backend/vault/documents.py`, `backend/documents/private_worker.py`, `private_ocr.ps1`: selected encrypted document storage in the existing vault; bounded local text/PDF/DOCX parsing and Windows image/scanned-PDF OCR.
- `backend/api/vault_live.py`, existing application/router hooks and `docs/API_AUTH_MATRIX.md`: authenticated private HTTP channel, exact broker approvals, shutdown cleanup.
- `frontend/src/components/LiveFormAssistant.tsx`, `VaultPanel.tsx`, `FormReviewPanel.tsx`, App/WebSocket hooks: live workflow, document review, conflict handling, corrections, approvals and browser closure.
- Backend/HUD tests and `scripts/verify_live_form.py`: regression checks plus the separately identified actual public-site acceptance.

## 3. How to run and verify

Start JARVIS through its existing launcher. Say/type “JARVIS, fill my application form,” or open **Memory & Files → Form Review**. Unlock the existing vault, provide a public HTTPS form URL, and approve its exact opening. Inspect the actual field list before supplying relevant documents or missing information. Document saving is local; selecting a file for a website is a separate external action.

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
& .\scripts\test.ps1
```

## 4. Tests

Keep these evidence categories distinct:

- Unit/security checks: URL restrictions, every new route's authentication/matrix entry, exact T3 approvals even with Turbo/trust, encrypted storage and replay refusal.
- Mocked HUD integration: approvals/denials, document conflicts and correction, no duplicate field writes on Next, separate submission, lock and late-response cleanup. These do not establish real website functionality.
- Owned Chromium fixtures: actual browser validity errors and recovery, unmapped required-field detection, multi-page schema changes, fresh submission snapshots, refusal of destructive/payment/authentication controls, and browser shielding. These are explicitly local fixtures.
- Real external acceptance: `scripts/verify_live_form.py` fills seven actual Selenium controls, verifies exact uploaded bytes, follows the authorized index link and returns, rejects replay, and stops before submission. Its screenshot contains only approved disposable sample data.
- Real local OCR: Windows OCR was separately exercised on an actual in-memory sample image; OCR accuracy on identity documents or marksheets is not guaranteed.

Raw command output is captured using `*>&1 | Tee-Object -FilePath docs/evidence/<run>.txt`. Runtime databases, selected sample files and the actual-site screenshot are under `%LOCALAPPDATA%\JARVIS\test-runs`, outside OneDrive. Final verification results and any unrelated full-pipeline failures are recorded in the accompanying evidence.

## 5. Evidence

Final verification on 2026-10-30 used an isolated export of the exact staged sources. `scripts/test.ps1` reported **702 backend tests passed**, **104 HUD tests passed**, **54 robotics unit tests passed**, clean Ruff, and no Mypy issues in **190 source files**. The production build and token-hygiene check passed. The runner exited **1** because both unrelated robotics browser acceptance scripts received `ERR_CONNECTION_REFUSED` for `http://127.0.0.1:5173/?view=robotics_studio`; no viewer service was started and no robotics phase was advanced. This is not an all-green full pipeline.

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
