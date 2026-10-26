# Saved model preferences — 2026-10-26

## 1. Summary

Model choices now survive a full backend restart. WebSocket chat and REST settings share one router, and both selection paths save to the existing local SQLite settings store. Explicit choices are restored before clients connect and are retained during installed-model discovery.

## 2. Files changed

Model router, settings store, startup lifecycle, REST role update and WebSocket selection handler; model availability/notification UI; protocol and SQLite regression tests; `scripts/verify_model_preferences.py`; authentication matrix and user guidance. Integration preserves the completed memory milestone and the original uncommitted robotics work. The operator parser and workflow engine also reject incomplete or model-invented outgoing messages.

## 3. How to run and verify

In **Settings → Models & Brain**, choose an installed model. **Saved fast chat model** appears after the database commit. Quit JARVIS normally and reopen it; the same choice should remain selected. The role configuration panel reflects the shared router.

If a saved model is removed from Ollama, its preference is retained and the UI reports it unavailable. Choose another installed model to recover. The application does not download or silently substitute a model.

## 4. Tests

- **Real SQLite:** new-router restoration; compatibility with existing `model_*` settings; blocked/malformed saved values; all-or-nothing batch validation; database-trigger failure rollback; concurrent saves.
- **Mocked transport/UI:** failed WebSocket save keeps the old model and the connection open; success is acknowledged only after a committed write; invalid input has a visible error; unavailable models are labeled honestly.
- **Real integration/end-to-end:** the production selector saved the installed `qwen2.5:3b` model, a second backend process restored it despite discovery, REST saved reasoning/tool choices, and a third process restored all three. A real blocked mixed update returned 400 and changed none of the configuration. All three test processes shut down normally. The harness uses real authentication/bootstrap values, with no mocked service results.
- **Unit/mocked operator safety:** 56 parser/operator tests passed. An incomplete WhatsApp request must ask for the recipient/body before reaching approval; the model cannot invent outgoing content or convert an unrelated request into a send. Explicit app-launch commands remain launches. No test dispatches a message.
- **Final combined regression:** Python 3.11, secret scan, Ruff, Mypy (149 files), **421 backend tests**, production build/token hygiene, **54 frontend tests**, and robotics unittests passed. The existing robotics mesh suite failed its step-count assertion (`Expected step count 840, got 910`); the robotics viewer suite timed out. The overall pipeline therefore failed. Raw output is retained unchanged in `docs/evidence/model-preferences-primary-pipeline.txt`. The earlier isolated-worktree pipeline is retained separately.
- **Native UI/manual automation:** backed up the user's database using SQLite's online backup API (`integrity_check=ok`), closed JARVIS normally, and launched the installed application. The maximized window restored the existing `llama3.2:3b` preference, showed Ollama online and the composer, and rendered a fresh clock result. Authenticated REST and WebSocket reads independently confirmed the same saved choice; window inventory returned HTTP 200 in 0.047 seconds and the backend remained responsive. This is a native desktop check, not a new microphone test; the user previously confirmed actual microphone recognition and an answer.

## 5. Evidence

```powershell
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -u scripts\verify_model_preferences.py *>&1 | Tee-Object -FilePath docs\evidence\model-preferences-real-restarts.txt
& scripts\test.ps1 *>&1 | Tee-Object -FilePath docs\evidence\model-preferences-primary-pipeline.txt
```

Actual output includes:

```text
PASS real fresh backend process 2 : saved fast-chat preference survived startup and discovery
PASS real full restart: all three saved roles restored; blocked mixed update changed nothing
PASS three distinct backend processes; graceful shutdown; zero uncaught browser errors
```

The final focused gate reported `All checks passed!`, `Success: no issues found in 144 source files`, and `14 passed in 15.09s` (`model-preferences-focused.txt`). Other raw logs include `model-preferences-build.txt` and the full pipeline. The real restart harness uses a separate database, credentials, backend port, and browser state under local AppData; it does not change the running desktop's model preference. Screenshot: `%LOCALAPPDATA%\JARVIS\development-evidence\model-preferences-restored.png`.

The real restart harness was repeated against the final merged primary code: `model-preferences-primary-restarts.txt` again reports all three processes passing with zero uncaught browser errors. Native evidence is in `model-preferences-native-backup.txt`, `model-preferences-native-status.txt`, and `model-preferences-native-result.txt`; the last records `PASS actual native backend authenticated WebSocket model matches saved SQLite choice: llama3.2:3b` and the persisted fresh clock answer at **02:41:11 PM local time**. Outgoing-message regression output is in `model-preferences-message-safety.txt`.

## 6. Not done / limitations / known issues

No model download, throughput tuning, Android app, or phone-call integration is added. CMF Phone 1 is confirmed, but the latest device check found zero authorized ADB devices; Android version/capabilities remain unverified. Existing robotics acceptance failures are not hidden by the focused checks.

## 7. Security and privacy notes

Authentication and model-role policy remain enforced. Saved privileged roles are revalidated on startup. Invalid stored entries are ignored without deleting user data. No new endpoints, permissions, services, credentials, or dependencies are introduced. Model selections stay in the existing local SQLite store outside OneDrive. Atomic SQLite writes prevent a rejected batch or failed save from partially updating settings.

Existing exact-recipient/content T3 confirmation remains mandatory. Incomplete outgoing messages now stop for clarification before the approval broker; local model inference cannot supply recipient or body. The operator fallback also uses the shared selected tool model and rejects policy-blocked models. No messages or phone calls were sent.

## 8. Decisions and deviations

Reused `model_<role>` keys and the existing database rather than introducing another configuration file. Removed the duplicate WebSocket router that prevented REST settings from controlling the actual chat router. Automatic discovery continues to choose defaults only for roles without an explicit saved choice. Errors use the existing authenticated WebSocket `error` message; successful acknowledgements add `persisted=true`.

The combined pipeline exposed an existing hybrid-parser safety defect: `Send WhatsApp message to Rahul` sometimes reached approval because the model invented its missing body. Added a narrow deterministic guard and regression tests instead of hiding this failure through a mocked passing integration test. All original user robotics edits and unrelated files remain outside this commit.

## 9. Proposed next phase ("Approved to continue?")

Continuation is already approved. Continue Windows workflow/usability verification from the deployed, saved-preference build. Android implementation follows actual device/version validation as required by the master directive; the CMF Phone 1 is not yet connected/authorized for that check. Separate robotics gates remain in force.
