# Personal memory and selected document catalog — milestone 2

## 1. Summary

Memory Center now manages explicitly chosen non-sensitive facts and preferences, corrections, expiry, and reversible archives. Approved active facts are retrieved locally with FTS5. The selected document catalog stores an exact local path, title, category, SHA-256, size, and media type. It verifies the original file without copying, extracting text, or uploading it.

Acceptance criteria: a fact survives a real backend restart; corrections require broker approval; expired, unapproved, archived, and recognizable sensitive legacy facts cannot enter recall; document changes are detected by hash; duplicate approved deliveries cannot create duplicate records; every new route requires authentication; the production HUD exposes these controls. These criteria were exercised using isolated harmless fixtures.

## 2. Files changed

- `backend/storage/migrations.py`, `memories.py`, and new `personal.py`: migration 7, bounded retrieval, retention, atomic pre-change revisions, and explicit document metadata.
- New `backend/tools/builtin/personal.py` and `backend/api/personal.py`, plus tool registry/executor and existing memory endpoints: common confirmation, redacted audit parameters, duplicate suppression, and file validation.
- `backend/assistant/local_commands.py`, `backend/brain/context.py`, and selected memory-related WebSocket changes: explicit remember/recall/catalog queries, bounded untrusted memory context, and refused-sensitive-input handling.
- New `frontend/src/components/PersonalCenterPanel.tsx` and associated tests, plus `App.tsx` and navigation tests: preview, approve/deny, correction, retention, archive/restore, search, and hash verification.
- `backend/tests/test_personal_center.py`, storage/context tests, `scripts/verify_personal_center.py`, README, and `API_AUTH_MATRIX.md`: acceptance, regressions, and usage documentation.

## 3. How to run and verify

Launch JARVIS using the desktop shortcut after rebuilding the frontend, or use `scripts/dev.ps1`. Open **MEMORY & FILES → Memory Center**. The installed launcher uses this checkout; an already running backend must restart to load changed Python source. Development did not close or restart the user's running assistant.

Enter a harmless preference, choose its category and retention, and select **Preview saved memory**. Review the exact values, then approve or deny. Use **Edit memory** to correct it. Archive removes it from recall while retaining local history; **Show archived records → Restore memory** restores it, subject to its existing expiry. Archive always requires a T4 ticket. Expiry stops recall, rather than securely erasing the record or revision history.

For the document catalog, paste the absolute path of one supported file within an allowed folder, enter its title/category, and select **Inspect and preview document**. Review the exact path and SHA-256 before approval. **Verify file** distinguishes available, changed, unavailable, archived, and cancelled states. Archiving a catalog record preserves the original file.

Chat supports explicit `remember that ...`, `what do you remember about ...`, and selected-catalog queries such as `find my marksheet`. Normal memory writes still require approval. Model generation may use at most three relevant facts of at most 400 characters each. Saved instructions never grant tool permissions.

Reproduce the real acceptance run from the repository root:

```powershell
npm --prefix frontend run build
.venv/Scripts/python.exe -u scripts/verify_personal_center.py *>&1 | Tee-Object -FilePath docs/evidence/memory-m2-real-final.txt
```

The script creates its own runtime and harmless document under local AppData, starts an owned loopback backend, saves approved records, stops and restarts only that backend, then exercises the production HUD in Playwright. It does not use the user's personal documents or production database.

## 4. Tests

- **Unit / mocked integration:** isolated SQLite and FastAPI TestClient tests cover exact approval binding, duplicate delivery and consumed ticket replay, legacy endpoint broker enforcement, correction/reopen/revisions, expiry, reversible archives, bounded local retrieval, sensitive refusal, redacted audits, hash mismatch, unsafe paths, kill switch, migration recovery, and bounded untrusted context. Mocked chat dispatch verifies recognizable secret input is not retained or forwarded by the explicit remember path. These tests do not prove arbitrary PII recognition.
- **Frontend component integration:** four Memory Center tests use mocked HTTP responses to check preview before mutation, approval/denial, error honesty, retained expiry, and archive filtering. Navigation regression tests check the new default view; legacy panel tests remain.
- **Real integration / end-to-end:** an actual backend process and SQLite database survived restart; the saved preference was retrieved afterward; real HTTP rejected missing authentication; the production React HUD persisted a correction only after approval; changing the owned document produced `changed` in the catalog. No browser errors were reported.
- **Manual verification:** visual inspection of the actual production HUD screenshots. No human microphone, credential, portal, or external submission test was performed.

The focused memory/storage run passed **35 tests**. An export of the staged backend source passed **51 memory/storage/context/WebSocket tests**; the log records the actual imported module path outside the working checkout. All **52 frontend tests** passed after correcting the navigation assertions, and the production build passed. The complete pre-commit pipeline is also run and reviewed; unrelated robotics acceptance is outside this milestone.

The final `scripts/test.ps1` run passed Python 3.11.9, secret scanning, Ruff, mypy (**147 source files**), **397 backend tests**, production build/token hygiene, **52 frontend tests**, **54 robotics unittests**, and the real R3.1 viewer acceptance. Its overall exit is nonzero because the existing robotics live-stepping assertion expected **790** steps and observed **855**. That unrelated mesh/button acceptance failure remains unresolved; no robotics source is included in this commit. An earlier full run also caught a frontend test assertion typing issue, which was corrected and is clean in the final run. The complete final raw pipeline log remains locally in `docs/evidence/memory-m2-pipeline-verified.txt`; the noisy cross-subsystem trace is not committed.

## 5. Evidence

Raw evidence is captured directly using `*>&1 | Tee-Object -FilePath ...`; it is not reconstructed or edited.

```powershell
.venv/Scripts/python.exe -u -m pytest -q -c backend/pyproject.toml backend/tests/test_personal_center.py backend/tests/test_storage.py *>&1 | Tee-Object -FilePath docs/evidence/memory-m2-final-unit.txt
& scripts/test.ps1 *>&1 | Tee-Object -FilePath docs/evidence/memory-m2-pipeline-verified.txt
```

Actual focused output:

```text
35 passed in 9.69s
Success: no issues found in 147 source files
All checks passed!
51 passed in 44.76s
Tests  52 passed (52)
PASS real API: unauthenticated 401; approved preference and exact document reference saved
PASS real process restart: persisted preference retrieved by FTS5; document metadata retained
PASS real production HUD: corrected preference saved only after exact approval
PASS real catalog: original hash verified; changed file reported changed; no browser errors
```

See `memory-m2-final-unit.txt`, `memory-m2-staged-exact.txt`, `memory-m2-frontend-final.txt`, `memory-m2-build-final.txt`, and `memory-m2-security-final.txt`. Actual real integration output is saved in `memory-m2-real-final.txt`. The screenshots stay in that run's `%LOCALAPPDATA%\JARVIS\test-runs\personal-live-22d613931ac943f5879c4cf2827894d8` directory, outside OneDrive. Earlier scratch/failure output remains local and is not presented as passing evidence.

Final pipeline output includes `397 passed in 187.46s (0:03:07)`, `Tests  52 passed (52)`, and `[PASS] Robotics Cluster R3.1 Viewer v2 suite passed.` The separate commit scan reports `Staged source and raw evidence: 32 files; 0 new secret findings` and `Known session credentials in staged source and evidence: 0` (`memory-m2-commit-scan.txt`). Two existing baseline findings are harmless legacy test fixtures; no secret-scanning baseline change is included in this milestone.

## 6. Not done / limitations / known issues

- This completes the second focused milestone, not the full universal assistant request. Credential vault, supported autofill, document OCR/text extraction, copied/encrypted document storage, form mapping, JEE portals, Android, and general cross-application workflow planning are not delivered here.
- Memory storage and revision history are ordinary local SQLite for non-sensitive facts. Recognizable passwords, keys, private numeric identifiers, and selected private categories are refused; pattern matching is not exhaustive PII detection. Do not enter secrets. The private vault is explicitly unavailable.
- Retrieval is local lexical FTS5, capped at five facts. Semantic/vector ranking and automatic conversation-wide fact extraction are unavailable. The compatibility method name `search_memories_hybrid` remains for existing callers but performs no embedding request.
- The catalog supports PDF, PNG/JPEG, text and DOCX files up to 25 MiB. It stores references only. There is no native file picker, folder scan, relocation detection, file opening/upload, text search within files, or document metadata editing after registration. A changed/moved file must be inspected and explicitly cataloged again.
- The view lists at most 100 memories and 100 catalog records. Revision preimages are retained for audit/recovery; a dedicated revision-browser or automatic rollback action is not implemented. A correction can be entered through the approved editor. Existing data-wipe behavior was not redesigned by this milestone.
- Approval tickets are process-local. A preview from before a backend restart must be prepared again with a new task. Durable command receipts preserve previous outcomes and do not authorize fresh work.
- Tests use harmless fixtures. They do not establish model quality, inference speed, arbitrary real-document interpretation, or readiness for external submissions.

## 7. Security and privacy notes

All new routes inherit the existing authenticated loopback session, Host/Origin checks and JSON enforcement. T2 operations use the common broker or an already scoped trust grant; T4 archive never bypasses exact confirmation under Turbo or trust grants. The selected document hash is checked both before approval and at execution. Canonical local paths, allowlisted folders, size/type limits, secret-file exclusions and reparse-point rejection apply. Original files are not modified.

Personal record updates save their actual preimage in the same SQLite transaction before mutation, with kill checks before commit. Memory content, document paths and search queries are redacted in tool audit parameters. Bounded memory snippets are labeled untrusted and cannot acquire system authority; a model turn using them is tainted for tool gating. Recognizable sensitive input refused by explicit chat remember commands is replaced by a redacted marker in conversation storage.

Runtime databases, secrets, test documents and screenshots remain outside OneDrive. The pre-change source snapshot is `%LOCALAPPDATA%\JARVIS\development-backups\memory-m2-20261026-132923`. No new dependency, service integration, administrator access, real credential, external message, upload, account, payment, portal submission, or robotics phase advancement was used.

## 8. Decisions and deviations

Reused the existing database, confirmation broker, ToolExecutor, emergency controls, durable command receipts and HUD. Removed unused embedding requests instead of describing FTS5 as semantic retrieval. Preserved master prompts and unrelated desktop/robotics changes. Explicit selection and reference-only cataloging keep this milestone bounded; vault and document ingestion require separate implementations.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already authorized. The next focused milestone can add approved document ingestion and useful local document search, with a HUD and independent acceptance. Credential and external-action boundaries remain in force; robotics phase gates are unchanged.
