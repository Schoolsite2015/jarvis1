# Approved document ingestion and local search — milestone 3

## 1. Summary

Memory Center can separately approve text extraction for one explicitly cataloged document. TXT, PDF text layers, and DOCX body paragraphs (including tables) become a persistent local FTS5 index with source locations. Search returns at most five excerpts, checking the current source hash before exposing cached text. Changed, unavailable, and archived sources are excluded.

Acceptance covers exact approval before extraction, real parsers, persistence across a backend process restart, source citations, no duplicate mutation on replay, reindex approval for changed content, preserved prior snapshots on failure, unsafe input limits, cancellation, authentication, untrusted-data gating, and a matching production HUD.

## 2. Files changed

- `backend/documents/{text,worker,extraction}.py`: bounded parsers and an owned cancellable worker with structured binary stdin and no shell.
- `backend/storage/document_index.py`, migration 8, catalog metadata, and wipe coverage: atomic index replacement, prior revisions, FTS5, and source verification.
- `backend/tools/builtin/documents.py`, tool registry/executor/base, Personal Center API, local commands, context builder, and the document-output WebSocket hunk: broker approval, redacted query audits, untrusted output, and exclusion of document search text from later model context.
- `frontend/src/components/DocumentSearchPanel.tsx` and `PersonalCenterPanel.tsx`: separate extraction/reindex preview, index statistics, cited plain-text results, and excluded-source reporting.
- Parser/API/privacy tests, HUD tests, real acceptance script, README, and API authentication matrix.

## 3. How to run and verify

Build the frontend (`npm --prefix frontend run build`) and restart JARVIS to load backend changes, or use `scripts/dev.ps1`. Open **MEMORY & FILES → Memory Center**. Register one ordinary non-sensitive document using the existing catalog preview and approval, then select **Preview text indexing**. Review its exact path/hash and the local-text-storage notice before approving. Catalog approval alone does not extract text.

Use **Search document text** for words from the document. Results include title, page/line/paragraph location, original path, index time, and SHA-256. Search terms use local prefix matching joined with AND, not semantic reasoning. The chat command `search my documents for astronomy` returns the same local excerpts without model generation.

If the file changes, cached results are excluded. Select **Preview text reindexing** to inspect the new hash, then approve replacement of the local index/reference hash. A failed extraction preserves the prior index and metadata. Archive remains an exact T4 action, excludes the entry from search, and preserves both original file and local index; restoring it re-enables results only when source verification passes.

Reproduce the real isolated acceptance:

```powershell
.venv/Scripts/python.exe -u scripts/verify_document_ingestion.py *>&1 | Tee-Object -FilePath docs/evidence/documents-m3-real-hud.txt
```

The script creates only a harmless owned TXT fixture and runtime under local AppData, starts its own authenticated loopback API and production asset server, approves cataloging/indexing, verifies a real process restart, searches in the HUD, changes its own fixture, and approves reindexing in the HUD. It closes only its own processes/browser. It does not restart the user's running assistant or ingest the user's real documents.

## 4. Tests

- **Unit / isolated integration:** real TXT/PDF/DOCX parser bytes, PDF text-page citations, DOCX table paragraphs, exact broker/hash binding, duplicate receipts, transaction revisions, failure preservation, changed/missing/archived exclusion, bounded query/results, encoding, corrupt/empty/encrypted files, XML entity refusal, ZIP entry bounds, oversized text, kill rollback, actual owned-worker timeout/cancellation/reaping, wipe coverage, redacted audits, T1 demotion after untrusted search, and omission of chat excerpts from later model context. These use harmless generated fixtures; TestClient tests are not a claim of a real GUI or external portal.
- **Mocked frontend integration:** separate preview before ingestion, exact approval resumption, cited results rendered as text (no HTML execution), errors, excluded sources, image extraction unavailable, plus existing memory controls.
- **Real integration / end-to-end:** live HTTP rejected unauthenticated search, real worker extracted the fixture, duplicate approved delivery preserved the result, a new backend process searched persisted text/citations, and the production HUD excluded a changed source and approved an exact reindex. No browser errors were reported.
- **Manual verification:** visual inspection of the real production HUD screenshot with index statistics, source hash/location, and the updated excerpt. No real credentials, microphone, external submission, or model-quality claim is involved.

Focused runs passed **48 backend tests** (document ingestion plus memory/storage) and **8 HUD tests**; mypy passed **156 source files**, Ruff passed, and the production build passed. The final privacy/context/tool regression run passed **80 tests**, then **41 ingestion/tool/approval tests** passed including the non-bypassable ingestion guard. An export of the staged source passed **91 tests, with one unrelated real-model inference test deselected**; its log records the actual imported source path outside the working checkout. No model performance or quality claim is made.

The final complete `scripts/test.ps1` run, after the privacy and exact-approval guards, passed Python 3.11.9, secret scanning, Ruff, mypy, **437 backend tests**, production build/token hygiene, **58 frontend tests**, and **54 robotics unittests**. Its overall exit is **1**: the unrelated robotics live-stepping check expected **730** steps and observed **810**, and the R3.1 viewer failed on one HTTP 500 console error. The raw final trace is `docs/evidence/documents-m3-pipeline-final.txt`, kept local rather than committing cross-subsystem output. No robotics source is part of this milestone. An earlier run also encountered robotics IPC/timing failures; these passed in the final run but are not claimed as repaired by this work.

## 5. Evidence

All test evidence is real command output captured directly with `*>&1 | Tee-Object -FilePath ...`. The focused command was:

```powershell
.venv/Scripts/python.exe -u -m pytest -q -c backend/pyproject.toml backend/tests/test_document_ingestion.py backend/tests/test_personal_center.py backend/tests/test_storage.py *>&1 | Tee-Object -FilePath docs/evidence/documents-m3-tests-2.txt
```

Actual output:

```text
48 passed in 12.67s
Tests  8 passed (8)
Success: no issues found in 156 source files
All checks passed!
PASS real API/parser: 401 without auth; separate approved ingestion; source-cited text; duplicate replay unchanged
PASS real restart: persisted extracted text and FTS5 citations retrieved in a new backend process
PASS real production HUD: cited results rendered; modified source excluded from search
PASS real production HUD: exact reindex approval updated hash/text; old text excluded; zero browser errors
```

See `documents-m3-tests-2.txt`, `documents-m3-hud-tests.txt`, `documents-m3-build.txt`, `documents-m3-final-regressions.txt`, `documents-m3-approval-final.txt`, `documents-m3-staged-tests.txt`, and `documents-m3-real-final.txt`. The final real acceptance repeated successfully after the history/scope guards. Screenshots remain outside OneDrive in `%LOCALAPPDATA%\JARVIS\test-runs\documents-live-e8b21cbce06f4ca789b8a22c795f5343`. Complete pipeline traces remain local rather than committing noisy unrelated robotics output.

Additional actual output: `80 passed in 71.65s (0:01:11)`, `41 passed in 39.52s`, and `91 passed, 1 deselected in 38.16s`. The staged source scan reported `Staged document source scan: 25 files; 0 new findings` and `Known session credentials in staged source: 0` (`documents-m3-security.txt`).

The final full-pipeline command was `& scripts/test.ps1 *>&1 | Tee-Object -FilePath docs/evidence/documents-m3-pipeline-final.txt`. Its actual output includes `437 passed in 163.98s (0:02:43)` and `Tests  58 passed (58)`. A scan including staged raw evidence reported `Staged source and raw evidence: 35 files; 0 new secret findings` and `Known session credentials in staged source and evidence: 0` (`documents-m3-commit-scan.txt`).

## 6. Not done / limitations / known issues

- OCR for images/scanned PDFs, encrypted PDFs, handwriting, layout reconstruction, headers/footers/comments/embedded objects, semantic retrieval, document question-answering, encrypted vault, autofill, form submission, and unrestricted universal workflows are not delivered here. Image catalog references still work; their indexing button is disabled.
- Limits: 25 MiB input, 100 PDF pages, 200,000 extracted characters, 2,000 segments, 500 chunks; DOCX ZIP expanded declarations total at most 50 MiB / 2,000 entries, body XML at most 8 MiB. TXT supports UTF-8 and BOM-marked UTF-16. Bounds fail the complete operation rather than silently storing a partial index.
- Each parser process is monitored for a 15-second limit and 512 MiB RSS limit; checks occur every 50 ms, not an OS sandbox or instantaneous hard cap. Tool execution also has a 25-second timeout. Parsers run as the standard user. No security boundary against an exploited native dependency is claimed.
- Extracted text and prior revisions are ordinary local SQLite. Recognizable secrets/private identifiers are refused, but pattern detection is not exhaustive; do not index sensitive documents. They can remain reference-only until a vault is implemented. Archiving excludes recall rather than physically erasing text/history.
- Search considers at most 30 candidate chunks and verifies at most five source files, returning five excerpts of at most 600 characters each. A source may change after verification; the hash records the checked snapshot, not a file lock. Excerpts are evidence from documents, not independently verified facts.
- Text/search approval does not send documents to a model. Marked local-search replies remain in user-visible chat history, while the context builder omits their content from subsequent model requests. Explicit model tool calls can display the same local results after generation; this milestone does not feed the extracted text back into inference.
- This selected-document index is separate from the pre-existing folder knowledge indexer. It does not scan folders, migrate legacy knowledge, alter robotics, install services, or redesign the existing data-wipe permission flow.

## 7. Security and privacy notes

The new search route inherits authenticated session, Host/Origin and JSON enforcement; its entry is in `API_AUTH_MATRIX.md` with an automated unauthorized-request test. The ingestion tool uses the existing authenticated action route and T2 broker, bound to document ID and exact source hash. It always requires exact approval, including under Turbo and unrelated/forged scoped-grant arguments. T3/T4 rules remain intact. Reindexing records actual prior metadata and chunks before replacement in one transaction; failure/stop rolls back. Original files are never changed by ingestion.

Existing canonical local path validation, allowlisted folder checks, secret-file exclusions and reparse rejection apply before reading. The worker receives bounded bytes, never executable model strings, file paths in shell commands, login material, or network instructions. DOCX links/macros are not followed; XML entity declarations are refused. Parser errors are generic and do not echo file content into logs. Search query audits redact the query; output is marked untrusted and taints its tool turn so T1 actions require confirmation.

Runtime databases, secrets, test documents, screenshots, and source snapshots live outside OneDrive. The pre-change source snapshot is `%LOCALAPPDATA%\JARVIS\development-backups\documents-m3-20261026-182815`. No new dependency or external integration was installed. No administrator access, credentials, real private IDs, uploads, external messages, accounts, payments, or portal submissions were used.

## 8. Decisions and deviations

Kept ingestion explicitly separate from reference cataloging and reused the existing broker, durable command receipts, catalog, audit layer and HUD. Used existing pypdf and standard-library ZIP/XML parsers; no unused embedding requests or fabricated OCR output. Preserved master prompts and unrelated changes. Review added a model-context omission boundary for stored local-search excerpts rather than treating chat-history persistence as permission to share document text with inference.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already authorized. A next focused milestone can add verified field mapping and review-only form assistance, keeping external submission behind exact confirmation. Encrypted-vault access and document question-answering require their own explicit data-handling design. Robotics phase gates remain unchanged.
