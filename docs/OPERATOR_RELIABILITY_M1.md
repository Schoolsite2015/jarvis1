# JARVIS operator reliability milestone 1 — 2026-10-26

## 1. Summary

Implemented and exercised the first operator repair milestone: a shared Windows application index, verified launcher with window reuse, durable command deduplication, serialized desktop workflows, step checkpoints, redacted append-only step audit records, bounded UIA helpers, exact text readback, and real Save As verification. The Memory Center, credential vault, unrestricted application agent, and application-form assistant are subsequent milestones.

Confirmed defects and their evidence:

- **Missing applications / WinError 2:** the old allowlist returned a bare executable name even when no candidate existed. Store recovery was limited to a single hardcoded package family. Packaged applications need their registered AUMID rather than an assumed executable on PATH. The new index selects an enabled, validated executable or registered package identity before launch. Real Chrome, Calculator, WhatsApp, and Notepad windows were observed.
- **Repeated windows and text:** the old workflow resume function unconditionally marked any run running, then executed every step from index zero. It neither required a single-use approval nor skipped previously completed steps. A controlled replay against the preserved old source called launch, typing, and save **21 times each**; the repaired engine called each **once**. Chat messages previously received a new server-generated ID on each delivery, and parallel requests could share the physical desktop. The agent also retried side-effecting tools after failed verification. These paths now have command receipts, execution locks, checkpoints, and conservative handling of uncertain outcomes. Old logs lack enough correlated request IDs to prove which transport event triggered the user's historical 20-window incident; the confirmed replay defect must not be confused with a proven reconstruction of that incident.
- **Repeated text accepted as correct:** old readback used substring comparisons, including `hello in hellohello`, and a fallback reported success without readback. Exact equality now gates completion; partially successful input is not replayed.
- **Failed Save As:** the old adapter selected an unspecified Edit control, used an unsupported selector, waited arbitrary delays, closed the document, and silently wrote the file directly if the dialog failed. The new implementation locates the common dialog and filename/Save controls by automation identity, verifies filename readback, checks dialog closure, and verifies exact disk content and its SHA-256. It never substitutes a filesystem write for a requested GUI save. Initial live testing also exposed COM/UIA hangs; disposable MTA worker processes now bound those calls and make cancellation observable before acknowledgement. A verified click on the identified Save control completed the real test.

## 2. Files changed

- `backend/tools/application_index.py`, `application_launcher.py`, `allowlist.py`: common inventory, canonical executable validation, package identity configuration, matching, refresh, persistence, process/window observation, and reuse.
- `backend/operator/computer.py`, `worker.py`, `execution.py`, `native_windows.py`, `known_folders.py`: reusable document controls, isolated UIA execution, durable command receipts, Windows observation, and redirected known-folder resolution.
- Operator engine, models, slots, the `notepad_write` recipe, and the compatibility Notepad adapter: single desktop ownership, step IDs/checkpoints, approval consumption, cancellation, progress, exact readback, safe save targets, and typing without an unsolicited save.
- Agent loop and its evaluation expectation: serialize a run, retry read-only tools only, halt dependent steps on failure, and refuse replay of uncertain side effects.
- API/WebSocket routes, `restore_file_snapshot` tool, registry, and auth matrix: consistent approval enforcement, responsive stop handling, bounded/deduplicated model tool calls, authenticated inventory, and snapshot restoration through the broker.
- Applications HUD, command task IDs, progress handling, frontend/backend regression tests, and real Windows/HUD acceptance scripts.

Unrelated robotics, benchmarking, database-backup, and diagnostics changes in the shared checkout are preserved and excluded from this milestone commit. Shared files are staged by the relevant hunks only.

## 3. How to run and verify

Restart JARVIS to load the changed backend and production frontend. Open **ACTIVITY → Operator Workflows** to inspect the application inventory, search it, and refresh it after installation/removal. Discovery itself does not enable an application. Existing executable/AUMID allowlists remain authoritative; portable executables can use the existing allowlist configuration without Python source edits.

Try “Open Calculator”, “Open WhatsApp”, or “Open Chrome”. “Open Notepad and write hello” now drafts without saving. An explicit save request shows a T2 preview unless covered by an applicable task/folder grant. A new file is required for GUI saving; overwriting an existing destination is refused in this milestone.

Use the global kill-switch button or **Ctrl+Alt+Shift+K** to stop. The WebSocket reader remains responsive during approved workflows and raw operator commands. Stop waits for the owned automation helper to terminate; unrelated user applications are not terminated. Interrupted or uncertain actions require state inspection rather than automatic replay.

Repeat controlled acceptance with:

```powershell
$env:PYTHONPATH = (Get-Location).Path
.venv/Scripts/python.exe -u scripts/verify_operator_repair.py *>&1 | Tee-Object -FilePath docs/evidence/operator-repair-real-windows-final.txt
.venv/Scripts/python.exe -u scripts/verify_operator_hud.py *>&1 | Tee-Object -FilePath docs/evidence/operator-repair-real-hud-final.txt
```

These scripts create a unique runtime/document directory under local AppData. They do not overwrite Desktop files. The Windows script closes only the successfully saved test tab.

## 4. Tests

- **Unit/mocked integration:** 20 simultaneous duplicate deliveries, ID/content mismatch, cancelled receipts, exact package allowlisting, fuzzy suggestions without automatic fuzzy execution, malformed identities, shortcut filtering, delayed window observation, no relaunch after timeout, completed approval replay, failed verification, cancellation between steps, owned-helper termination/timeout, raw WebSocket stop responsiveness, overlapping command cancellation, tainted and Ask-Everything gating, exact content/BOM checks, failed-save honesty, redirected folder selection, tool selection, snapshot broker approval/replay/rollback, and progress/audit records before side effects. The focused operator/content/agent regression run passed **77 tests**; the final safety/WebSocket run passed **29 tests**. A legacy WhatsApp unit test is now explicitly mocked so it cannot inspect or send through the real desktop.
- **Real integration / end-to-end:** 152 Windows app registrations indexed; Chrome (Win32), Calculator and WhatsApp (packaged) observed by exact identity and native windows; repeated requests reused windows. Notepad entered `hello`, saved through the real dialog, and produced exactly five UTF-8 bytes with SHA-256 `2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824`. Twenty resumed deliveries produced no extra windows or typing. The saved test tab was then closed.
- **Real HTTP/HUD:** an isolated backend returned 401 without authentication and 200 with it; 20 concurrent copies of one HTTP task produced one workflow and one completed launch step. The production React UI displayed inventory, search, permission labels, and refresh with no browser errors. The screenshot was visually inspected.
- **Manual:** visual review of the actual production HUD screenshot. This is not a claim of a human microphone or credential-entry test.
- **Full regression:** `scripts/test.ps1` passed Python 3.11, secret scanning, Ruff, mypy, **369 backend tests**, production build/token hygiene, **48 frontend tests**, robotics unittests, and R3.1 viewer acceptance. Its overall exit code is **1** because the existing robotics mesh/button test expected step count **825** but observed **900** during live stepping. The complete raw output remains locally in `operator-repair-pipeline-final.txt`; this noisy cross-subsystem trace is not part of the milestone commit. No robotics source was changed. A separate export of the exact staged source passed **81 operator/content/agent tests**, including final progress/audit/cancellation changes, independently of unrelated working-tree edits (`operator-repair-commit-tests.txt`).

## 5. Evidence

Evidence files are untouched raw command output captured with `*>&1 | Tee-Object -FilePath ...`.

```powershell
& scripts/test.ps1 *>&1 | Tee-Object -FilePath docs/evidence/operator-repair-pipeline-final.txt
.venv/Scripts/python.exe -u -m pytest -q -c backend/pyproject.toml backend/tests/test_operator_reliability.py backend/tests/test_websocket.py *>&1 | Tee-Object -FilePath docs/evidence/operator-repair-safety-complete.txt
```

Actual output excerpts:

```text
BEFORE {'operator_launch_notepad': 21, 'operator_notepad_type': 21, 'operator_notepad_save_as': 21, 'operator_register_artifact': 21}
AFTER {'operator_launch_notepad': 1, 'operator_notepad_type': 1, 'operator_notepad_save_as': 1, 'operator_register_artifact': 1}
PASS saved file independently read from disk: exact hello
PASS 20 duplicate workflow resumes caused no extra launches or typing; window counts 0 -> 1
PASS closed only the saved acceptance-test tab
PASS real HTTP: 20 concurrent deliveries -> one task, one completed launch step
PASS real production HUD: authenticated inventory, search, refresh, permission labels; no browser errors
29 passed in 6.07s
81 passed in 45.47s
```

See `operator-repair-before-after-replay.txt` (explicitly mocked baseline comparison), `operator-repair-diagnosis.txt` (read-only historical aggregates), `operator-repair-real-windows-final.txt`, `operator-repair-real-hud-3.txt`, `operator-repair-regressions-final.txt`, `operator-repair-safety-complete.txt`, and `operator-repair-commit-tests.txt`. Initial failed saves remain recorded in `operator-repair-real-windows.txt` and locally in `operator-repair-real-windows-2.txt`; they are not presented as successful integration.

The verified HUD screenshot is `%LOCALAPPDATA%\JARVIS\test-runs\operator-hud-ff1b78cb757d46f49ca581b07f4238d0\application-index.png`, outside OneDrive.

## 6. Not done / limitations / known issues

- This is the requested first complete reliability milestone. Encrypted private vault, new persistent-memory management, document import/category search, form mapping, JEE portal interaction, supported credential autofill, Android support, and general cross-application planning are not implemented by this change. Existing memory functionality is not claimed as newly verified here.
- The common UI engine currently supports verified document editing and Windows common Save As dialogs. Arbitrary menus, uploads, unfamiliar application workflows, screenshot interpretation, and arbitrary visual/mouse actions are not exposed as unrestricted agent capabilities.
- Start Menu shortcuts with arguments are deliberately excluded; scripts, command interpreters, reparse targets, and unapproved AUMIDs are not launchable through discovery. Publisher metadata may be unavailable. Default application associations and uninstall-registry enrichment are not implemented here. Discovery requires an interactive Windows environment; unsupported providers report unavailable.
- Fuzzy matches are suggestions. Launch requires an exact unambiguous enabled identity. Missing or ambiguous editor controls fail closed. GUI save refuses overwrites and does not automatically resolve overwrite, encoding, or nonstandard application dialogs.
- Unknown/interrupted side effects are not automatically resumed after restart. The durable checkpoint is retained for review. Command receipts return the original response on redelivery; current detailed state is available in the workflow list.
- Foreground-window restrictions, inaccessible UIA controls, locked/secure desktops, and unexpected user focus changes can stop a workflow. The HUD reports control progress; a separate always-on-top desktop overlay and comprehensive physical-input intervention monitor are outside this milestone.
- Unrelated robotics acceptance failures, if present in the full pipeline, remain outside this repair and outside robotics phase authorization.

## 7. Security and privacy notes

Testing sent no external messages, submitted no real forms, created no accounts, made no payments, and changed no credentials, login state, startup settings, or unrelated user documents. WhatsApp was launched and its package/window identity observed; conversation contents were not read or sent. No administrator access or new third-party dependencies/services were used.

Runtime databases, inventory cache, secrets, screenshots, and test documents remain under local AppData. The pre-change source snapshot is under `%LOCALAPPDATA%\JARVIS\development-backups\operator-repair-20261026-074751`. Historical production diagnostics queried aggregate counts and step IDs read-only; they did not print prompts or private document contents.

T2 actions retain broker/scoped authorization; taint demotes T1 and disables T2 trust bypass. T3/T4 retain explicit confirmation. Undo deletion now requires an exact single-use T4 ticket. Snapshot restoration now goes through T2 ToolExecutor approval, backs up current content, validates backup hash/scope, and verifies the restored file. Protected windows, password controls, process identities, focus and canonical file targets are checked. Model text is never interpolated into an executable shell command. The inventory PowerShell script is fixed discovery code only.

## 8. Decisions and deviations

Reused existing recipes, storage, confirmation broker, allowlists, tool executor, HUD and emergency controls. Application-specific recipe names remain compatible, while their document operations delegate to the common engine. Package identities are allowlist data rather than separate launching functions. Windows launch identity follows Microsoft's [AUMID documentation](https://learn.microsoft.com/en-us/windows/configuration/store/find-aumid).

An initial in-process threaded UIA approach was replaced after real tests exposed a hang. The final implementation uses bounded MTA helper processes with structured arguments/stdin, no shell, and cancellation that reaps only the owned helper. The old direct-save fallback was removed instead of preserving a false success claim. This phase does not advance robotics.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already authorized. The next focused milestone should extend the common control/verification layer and durable task-state review, then add explicitly managed profile memory and document-library capabilities. Credential-vault access and real external submissions remain separately confirmed; robotics gates remain unchanged.
