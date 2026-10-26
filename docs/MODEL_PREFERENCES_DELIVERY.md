# Saved model preferences — 2026-10-26

## 1. Summary

Model choices now survive a full backend restart. WebSocket chat and REST settings share one router, and both selection paths save to the existing local SQLite settings store. Explicit choices are restored before clients connect and are retained during installed-model discovery.

## 2. Files changed

Model router, settings store, startup lifecycle, REST role update and WebSocket selection handler; model availability/notification UI; protocol and SQLite regression tests; `scripts/verify_model_preferences.py`; authentication matrix and user guidance. Development is isolated from the concurrent memory milestone.

## 3. How to run and verify

In **Settings → Models & Brain**, choose an installed model. **Saved fast chat model** appears after the database commit. Quit JARVIS normally and reopen it; the same choice should remain selected. The role configuration panel reflects the shared router.

If a saved model is removed from Ollama, its preference is retained and the UI reports it unavailable. Choose another installed model to recover. The application does not download or silently substitute a model.

## 4. Tests

- **Real SQLite:** new-router restoration; compatibility with existing `model_*` settings; blocked/malformed saved values; all-or-nothing batch validation; database-trigger failure rollback; concurrent saves.
- **Mocked transport/UI:** failed WebSocket save keeps the old model and the connection open; success is acknowledged only after a committed write; invalid input has a visible error; unavailable models are labeled honestly.
- **Real integration/end-to-end:** the production selector saved the installed `qwen2.5:3b` model, a second backend process restored it despite discovery, REST saved reasoning/tool choices, and a third process restored all three. A real blocked mixed update returned 400 and changed none of the configuration. All three test processes shut down normally. The harness uses real authentication/bootstrap values, with no mocked service results.
- **Full regression:** Python 3.11, secret scan, Ruff, Mypy (144 files), **387 backend tests**, production build/token hygiene, **50 frontend tests**, and robotics unittests passed. Both robotics browser acceptance scripts could not connect to their test web server at port 5173, so the overall pipeline returned failure. Raw output is retained unchanged in `docs/evidence/model-preferences-pipeline.txt`.

## 5. Evidence

```powershell
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -u scripts\verify_model_preferences.py *>&1 | Tee-Object -FilePath docs\evidence\model-preferences-real-restarts.txt
```

Actual output includes:

```text
PASS real fresh backend process 2 : saved fast-chat preference survived startup and discovery
PASS real full restart: all three saved roles restored; blocked mixed update changed nothing
PASS three distinct backend processes; graceful shutdown; zero uncaught browser errors
```

The final focused gate reported `All checks passed!`, `Success: no issues found in 144 source files`, and `14 passed in 15.09s` (`model-preferences-focused.txt`). Other raw logs include `model-preferences-build.txt` and the full pipeline. The real restart harness uses a separate database, credentials, backend port, and browser state under local AppData; it does not change the running desktop's model preference. Screenshot: `%LOCALAPPDATA%\JARVIS\development-evidence\model-preferences-restored.png`.

## 6. Not done / limitations / known issues

No model download, throughput tuning, Android app, or phone-call integration is added. CMF Phone 1 is confirmed, but the latest device check found zero authorized ADB devices; Android version/capabilities remain unverified. Existing robotics acceptance failures are not hidden by the focused checks.

## 7. Security and privacy notes

Authentication and model-role policy remain enforced. Saved privileged roles are revalidated on startup. Invalid stored entries are ignored without deleting user data. No new endpoints, permissions, services, credentials, or dependencies are introduced. Model selections stay in the existing local SQLite store outside OneDrive. Atomic SQLite writes prevent a rejected batch or failed save from partially updating settings.

## 8. Decisions and deviations

Reused `model_<role>` keys and the existing database rather than introducing another configuration file. Removed the duplicate WebSocket router that prevented REST settings from controlling the actual chat router. Automatic discovery continues to choose defaults only for roles without an explicit saved choice. Errors use the existing authenticated WebSocket `error` message; successful acknowledgements add `persisted=true`.

## 9. Proposed next phase ("Approved to continue?")

Continuation is already approved. Continue Windows workflow/usability verification and integrate the independent memory milestone without discarding its edits. Android implementation follows actual device/version validation as required by the master directive.
