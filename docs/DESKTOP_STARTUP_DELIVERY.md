# Native desktop startup stability — 2026-10-26

## 1. Summary

The native dashboard now starts maximized to the current monitor's working area. This keeps the microphone and text composer visible in this computer's multi-monitor setup. Window inventory uses Win32 caption/bounds metadata, skips its own WebView2 process, and executes on FastAPI's worker pool so inventory cannot block the chat event loop.

## 2. Files changed

`backend/desktop/runtime.py`, `backend/computer_use/uia.py`, the existing `/computer-use/windows` handler in `backend/api/app.py`, and `backend/tests/test_desktop_startup.py`. The preceding diagnostics delivery report records the native finding. Unrelated robotics edits remain outside this change.

## 3. How to run and verify

Open the **JARVIS** desktop shortcut. The dashboard should fit the monitor and show the composer without manual maximization. Wait for **Ollama: Online**, then use **Check the time** or type a command. Window restore/resize remains available.

## 4. Tests

- **Unit/mocked integration:** a deliberately slow inventory provider must not delay `/health`; window metadata discovery skips its own process before reading its caption. Existing native asset/bridge/startup-permission tests also run. Focused result: **16 passed in 2.82s**.
- **Real integration:** the running native backend returned HTTP 200 with 11 visible external windows in 0.056 seconds, and its authenticated status remained responsive with AI reachable.
- **Manual native UI:** automatic maximization and the visible composer were inspected after relaunch. **Check the time** produced the new response `It is Monday, October 26, 2026 01:15:09 PM (Local).` JARVIS remained open and connected.
- **Full regression:** Python 3.11, secret scan, Ruff, Mypy (143 files), **373 backend tests**, production build/token hygiene, **48 frontend tests**, robotics unittests, and viewer acceptance passed. Mesh accuracy acceptance still failed (`Expected step count 770, got 835`), so the overall pipeline returned failure. Raw output is `docs/evidence/desktop-startup-pipeline.txt`; the repository is not declared release-clean.

## 5. Evidence

Raw output is captured directly using PowerShell `Tee-Object`:

```powershell
.venv\Scripts\python.exe -m pytest -q -c backend/pyproject.toml backend/tests/test_desktop.py backend/tests/test_desktop_startup.py
```

Actual output: `16 passed in 2.82s` (`desktop-startup-tests.txt`). The live inventory/status results are in `desktop-startup-real.txt`; focused native host tests are in `desktop-native-window-tests.txt`. Native visual verification is manual computer-use evidence, separate from headless browser tests.

## 6. Not done / limitations / known issues

This addresses startup sizing and a blocking inventory path. It does not replace explicit UI Automation control inspection or certify every desktop workflow. Existing robotics failures, Android implementation/pairing, and phone-call handling remain separate work. CMF Phone 1 is confirmed; its Android version and device connectivity remain unverified. The master directive requires actual device/version validation before selecting Android implementation details. Model selection persistence across a full backend restart still needs its own verification/fix.

## 7. Security and privacy notes

No endpoint, authentication exemption, permission tier, credential mechanism, startup persistence, or automation privilege was added. Window captions are returned only through the existing authenticated local route. No window contents are read for inventory. Explicit control inspection keeps the existing automation safety checks. Runtime data and test credentials remain outside OneDrive.

## 8. Decisions and deviations

Win32 metadata is sufficient for inventory and avoids UIA re-entry into the app's own WebView2 process. A normal synchronous FastAPI handler runs that operation in its worker pool, as described in [FastAPI's path-operation documentation](https://fastapi.tiangolo.com/async/#path-operation-functions). Windows maximization handles the active monitor/taskbar working area without guessing from the first screen's dimensions. The executable remains the existing project-backed launcher.

## 9. Proposed next phase ("Approved to continue?")

Ordinary continuation remains approved. Next Windows work is persisted model preferences and continued workflow acceptance. Android acceptance still requires the actual phone version and a user-confirmed device pairing. Robotics phase gates remain unchanged.
