# Immutable form-review corrections — milestone 5

## 1. Summary

Saved form-review sheets can be corrected by creating a linked new version. The original record remains intact. Loading a revision uses its historical field schema, rechecks saved sources and excludes stale values; it does not reopen or inspect a browser. Every new version uses the existing exact T2 broker approval with a before/after preview of additions, changes and removals.

Acceptance criteria: the original SQLite review contents remain byte-for-byte unchanged, denial writes nothing, approved replay creates one new version, source/parent changes block saving, private controls remain manual, and version links/citations survive a real backend restart. Real fixture observation must show unchanged source form values and zero edit/autosave/submit events. Tests distinguish unit, mocked integration, real browser/API/HUD and manual visual checks.

## 2. Files changed

- `backend/forms/review.py`: bounded historical inspections, source rechecks, mapping differences, parent digest checks and immutable linked inserts.
- `backend/storage/migrations.py`: additive migration 10 with an indexed nullable parent ID; sync/async partial-upgrade recovery preserves existing sheets.
- `backend/tools/builtin/forms.py`, registry and `backend/api/forms.py`: untrusted T0 revision loading; existing exact T2 saving previews differences.
- `frontend/src/components/FormReviewPanel.tsx`: revision editor, stale-source notices, cancel/deny/approve, source-version comparison and original/derived version navigation.
- `backend/tests/test_form_revisions.py`, `frontend/src/form-review.test.tsx` and `scripts/verify_form_reviews.py --revisions`: isolated and real acceptance checks.
- README, authentication matrix and raw command evidence. Unrelated companion, receptionist, voice, desktop and robotics work is preserved and excluded from this milestone's commit.

## 3. How to run and verify

Rebuild/restart JARVIS, open **Memory & Files → Form Review**, open a saved sheet and choose **Revise this sheet**. The editor explicitly identifies the historical schema. It retains only previously selected values whose sources still pass verification, plus non-sensitive user-entered values clearly labeled as having no independent verification. Changed, expired, archived or unavailable sources are left unmapped. It does not silently select newer personal data.

Search and select replacement facts/document quotes explicitly. Clear a proposed value to omit it from the new version. At least one mapping is required. **Cancel revision** discards the in-memory editor. **Preview local review sheet** shows the original ID and each added/changed/removed mapping, including before/after values, source text and abbreviated source versions. A source-version change counts as a change even if the value is identical. Mapping order alone does not create a new version.

Approve to create a linked sheet, or deny without saving. **Open original** and **Open derived version** navigate immediate version links. Revising an earlier sheet creates a branch; there is no automatic replacement of a global latest version. Historical records remain available with their original values and citations.

Real acceptance, from the repository root:

```powershell
npm --prefix frontend run build
.venv/Scripts/python.exe -u scripts/verify_form_reviews.py --revisions *>&1 | Tee-Object -FilePath docs/evidence/forms-m5-real-hud.txt
```

The script starts only an owned local fixture/backend/browser/HUD, seeds harmless test facts/documents, changes its own source fixtures, performs denial and approval through real HUD controls, replays the approved request and restarts its backend. Independent fixture probes check its own inputs and event counters; a direct SQLite query compares original review contents. Test probes are not production capture functionality. Cleanup targets only owned backend/browser processes with process identity checks.

## 4. Tests

- **Unit / isolated integration:** authentication/matrix, added/changed/removed mappings, no-op/order handling, exact approval, denial, argument tampering, duplicate receipts, parent changes/removal, a parent-change race after validation but before the transaction, stale source exclusion, source-version-only changes, source changes after approval, private fields, expiry, stop, wipe, branch links and restart with no browser launch.
- **Real SQLite migrations:** upgrade a version-9 database preserving historical JSON; resume an interrupted upgrade where the new column already exists; verify synchronous and asynchronous migration runners and repeat invocation.
- **Mocked frontend integration:** stale values omitted, explicit correction, before/after preview, frozen approval fields, stable task ID, linked save/navigation, cancel and denial. Existing form-review tests remain included.
- **Real integration / end-to-end:** real production HUD, loopback authenticated API, isolated browser and SQLite; explicit fresh source selection after stale values are excluded; reviewed changes/removal; denial; approval/replay; original review bytes unchanged; real process restart with lineage/citations intact; zero source form edits/autosaves/submissions and zero HUD browser errors.
- **Manual visual verification:** approval preview and version navigation screenshots inspected. This does not claim an external website, private identity, credential, upload/submission, accessibility certification or model-quality test.

The revision suite contains 13 cases, including parametrized parent-change and migration cases. The initial focused backend run passed 34 cases; the expanded forms/storage/documents/tools/approval/authentication regression run passed 126 cases. Six mocked HUD tests and a production build passed.

An independent export of the exact staged source, outside OneDrive and excluding unrelated working-tree changes, passed **142 backend tests, 1 deselected**, **12 mocked HUD/navigation tests**, Ruff, mypy (**168 source files**) and a production build. The omitted backend case requires a real Ollama model; this isolated run does not claim model acceptance. The staged export's production HUD and real backend/browser also passed the complete revision/restart acceptance. Its raw test log records the imported module path.

The mandatory shared-workspace `scripts/test.ps1` run passed Python 3.11.9 verification, the baseline secret scan, mypy (**180 files**), **529 backend tests**, **71 frontend tests**, the production build/token hygiene and **54 isolated robotics unit tests**. That run caught a forms registry import-formatting issue, corrected and followed by passing full backend Ruff checks in both the workspace and staged export. The pipeline remains red on separate robotics real-path mesh and viewer checks. Their changes are not included in this milestone. The final source-version-only test was added after that pipeline's collection and passed in the exact staged-source run.

## 5. Evidence

Raw evidence is saved directly using `*>&1 | Tee-Object -FilePath ...`, never edited or reconstructed.

```powershell
.venv/Scripts/python.exe -u -m pytest -q -c backend/pyproject.toml backend/tests/test_form_revisions.py backend/tests/test_form_reviews.py backend/tests/test_document_ingestion.py backend/tests/test_storage.py backend/tests/test_personal_center.py backend/tests/test_tools.py backend/tests/test_confirmation.py backend/tests/test_auth.py *>&1 | Tee-Object -FilePath docs/evidence/forms-m5-regressions.txt
& scripts/test.ps1 *>&1 | Tee-Object -FilePath docs/evidence/forms-m5-pipeline.txt
```

Actual output:

```text
126 passed, 1 warning in 57.42s
Tests  6 passed (6)
142 passed, 1 deselected in 74.60s (0:01:14)
Tests  12 passed (12)
Success: no issues found in 168 source files
529 passed, 1 warning in 210.39s (0:03:30)
Tests  71 passed (71)
AssertionError: Expected step count 755, got 820
PASS real revision HUD: stale values excluded; fresh sources explicitly selected; before/after changes and removal reviewed
PASS real revision broker/disk: denial saved nothing; approval/replay created one linked version; original SQLite review bytes unchanged
PASS real revision restart: original/child lineage and exact citations persisted; historical revision loads without reopening browser
PASS independent source check: values unchanged; zero edit events, zero autosaves, zero form submissions; zero HUD browser errors
```

See `forms-m5-regressions.txt`, `forms-m5-hud-tests.txt`, `forms-m5-build.txt`, `forms-m5-lint-final.txt`, `forms-m5-types-final.txt`, `forms-m5-real-hud.txt`, `forms-m5-staged-tests.txt`, `forms-m5-staged-hud.txt`, `forms-m5-staged-build.txt`, `forms-m5-staged-lint.txt`, `forms-m5-staged-types.txt`, `forms-m5-staged-real.txt` and `forms-m5-security.txt`. Raw failed diagnostic/full-pipeline logs remain local and unedited; they are not included in the commit's curated evidence.

The exact staged source was exported to `%LOCALAPPDATA%\JARVIS\test-runs\forms-m5-staged-3104c526d6f84fb59256729b334a4580`; frontend dependencies were linked to the existing installed package directory without installing software. The final real runtime/screenshots are `%LOCALAPPDATA%\JARVIS\test-runs\forms-revisions-07058bca33e6478d80cd650db884e4fa`, outside OneDrive. The earlier workspace real runtime is `forms-revisions-d55b84343e774435a2914691ddfff820`. The pre-change source snapshot is `%LOCALAPPDATA%\JARVIS\development-backups\forms-m5-0099f930a500`.

## 6. Not done / limitations / known issues

This remains local review assistance. It does not fill a browser, change a document, copy values to the clipboard, export a file, attach/upload, submit, log in, retrieve secrets or use an external integration. The encrypted vault remains unavailable. A historical schema and current source versions do not establish that a live website is current or that a personal claim is true. Inspect a live form again before any future supervised filling operation.

Existing limits remain: at most 20 five-minute inspections, 30 controls, 20 mappings, five document sources and 250 characters per value. At least one mapping must remain; an empty sheet is not a deletion mechanism. Saved lists show the latest 30 sheets and each detail shows the latest 20 immediate derived versions. No recursive history dump, merge, schema editing, individual archive/delete or automatic migration rollback is added. Ordinary local SQLite remains unencrypted; recognizable sensitive data/private fields are refused, and pattern recognition is not exhaustive.

Source and browser verification are point-in-time checks. Parent presence/digest is checked again under the write transaction. A revision can branch from an earlier version; approval does not supersede other branches. Old review quotes remain historical data even when their source is changed or archived. Existing full-data wipe includes all versions and revision preimages. No older record is overwritten to represent a correction.

The full shared-workspace pipeline is not green: robotics mesh accuracy reported `Expected step count 755, got 820`; the R3.1 viewer acceptance failed with `Page.wait_for_function: Timeout 20000ms exceeded`. These remain separate unresolved checks and no robotics fix/phase is claimed here. The initial import-formatting failure was corrected and full Ruff was rechecked successfully; the raw pipeline log retains its original failure output.

## 7. Security and privacy notes

The new POST route inherits session authentication and strict Host/Origin/JSON enforcement, is listed in `API_AUTH_MATRIX.md`, and has an unauthorized-request test. Loading a revision is T0, bounded and in memory only. Source-bearing results remain untrusted/tainted; they cannot authorize a higher-tier action. Source queries and mappings remain audit-redacted, and the revision loader redacts its supplied ID. It does not accept arbitrary schema or parent IDs in save mappings.

Saving keeps exact single-use broker approval under Turbo/scoped grants, revalidates field constraints, active source versions/quotes and the original sheet digest, and writes only a new sheet plus a null-preimage create entry in one transaction. Stop/failure rolls back. Durable command receipts suppress duplicate delivery. Private/protected fields and source-input-value shielding are unchanged. No new dependency, cloud service, elevated process or runtime data under OneDrive is introduced.

The explicit initial staged-file scan found zero candidates in 12 source/document files. Five local runtime credentials were compared in memory against staged content, with zero matches; their values were not printed.

The final release check scanned 25 staged source/document/evidence files with zero candidates and repeated the five-value credential comparison with zero matches. All nine changed Python/React sources matched the exact staged export used by the passing tests and real acceptance. Selective index checks excluded unrelated receptionist/companion/robotics changes. Raw release output is `forms-m5-commit-scan.txt`.

## 8. Decisions and deviations

Used immutable linked versions instead of in-place edits. Kept revision loading distinct from live-browser inspection and retained explicit source selection rather than silently rebasing changed personal facts. Added a nullable indexed parent column and partial-upgrade guards to support existing databases without rewriting their JSON. Reused the existing broker, SQLite, audit, receipts, source verification and HUD. No robotics phase was advanced.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already authorized. Next: a controlled handoff from a reviewed sheet to an explicitly inspected target, beginning with a local fixture and concrete preview/verification design. Any browser writes, private data, uploads or real external submissions retain their applicable approval boundaries; robotics gates remain unchanged.
