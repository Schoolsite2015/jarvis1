# Receptionist: native Windows delivery

## 1. Summary

The controlled voice Call Center is deployed in the installed, project-backed Windows JARVIS application. A normal close released its backend and desktop lock; launching the existing JARVIS.exe opened the updated native window with CORE CONNECTED and CALL CENTER. The separate encrypted Wi-Fi bridge stayed running. No public telephone service is enabled.

## 2. Files changed

Release `46acca285857015bebf351a8c4014f02ec4130ef` combines the verified receptionist and companion changes with the primary checkout's committed forms/operator work. The primary working tree received 105 source/evidence files. Its HEAD and index were left intact; 17 unrelated dirty files retained their exact hashes. The dirty WebSocket source was merged using normalized merge inputs while preserving its independent cancellation changes. This delivery adds raw deployment evidence and updates the feature reports.

## 3. How to run and verify

Launch `%LOCALAPPDATA%\JARVIS\application\JARVIS.exe`, then open CALL CENTER. English controlled microphone testing requires the user's consent checkbox and Start controlled test call; Stop receptionist closes capture. The Android 0.2.1 app continues using its existing chat-only pairing over Wi-Fi.

Executed in the primary checkout:

```powershell
.venv\Scripts\python.exe -m pytest backend/tests/test_receptionist.py backend/tests/test_companion.py backend/tests/test_companion_gateway.py backend/tests/test_desktop.py backend/tests/test_auth.py -q
```

Actual output: `83 passed, 1 warning in 7.16s`. `npm run build --silent` subsequently completed: `built in 5.24s`.

## 4. Tests

- Unit / mocked integration: the primary focused tests above passed. The complete mandated `scripts\test.ps1` ran before this evidence commit: Ruff, Mypy (179 files), 517 backend tests, production build/token hygiene, 69 frontend tests and 54 robotics Python tests passed. Overall the pipeline still fails its two existing robotics browser checks because their port-5173 server is absent. Those failures are retained, not waived or reported as passing.
- Real native integration: Windows JARVIS launched with the updated built assets; Computer Use opened CALL CENTER and observed CORE CONNECTED, loaded local speech providers, unchecked microphone consent and disabled Start. No real microphone permission or privacy control was automated.
- Real HTTP/process/data checks: live owner receptionist status returned 200, anonymous status 401, active calls zero; existing core status returned 200. The actual native/backend PID 20092 had the Administrators group disabled, medium integrity 8192 and a loopback-only core listener.
- Manual phone: the user confirmed connected and responding over Wi-Fi. Manual microphone testing for this new Call Center remains pending; prior synthetic-audio/browser end-to-end evidence is documented separately.

## 5. Evidence

Raw outputs are saved by `*>&1 | Tee-Object -FilePath docs\evidence\...`:

- `receptionist-primary-integration-applied.txt`: source integration, rollback location, unchanged unrelated files.
- `receptionist-primary-checks.txt`: actual primary tests and production build.
- `receptionist-native-backup.txt`: SQLite online backups and integrity checks before restart.
- `receptionist-native-shutdown.txt`: normal exit released ports 8000/47651; the bridge remained on 8443.
- `receptionist-native-live-final.txt`: real auth, process privileges and record preservation. The initial probe's incorrect assumption that devices were wrapped in an object is retained in `receptionist-native-live.txt`; the API correctly returns a list.
- `receptionist-native-pipeline.txt`: complete mandated pipeline, including the unresolved robotics browser failures.

The unedited native screenshot is `%LOCALAPPDATA%\JARVIS\development-evidence\receptionist\native-call-center.png`. Source rollback originals/hash manifest are under `source-integration-346002044d7f4ed99871f740bb68ab9b`; live SQLite backups are under `native-release-backup-f035d8ea9b2343aaaaa7485c929d4068`, both inside that local development-evidence directory. Initial source preflight and UI-close observations are retained alongside final evidence.

## 6. Not done / limitations / known issues

This is a controlled local voice session, not SIM or public-number answering. Hindi/Hinglish recognition remains experimental and inaccurate in the measured samples. Phone call-summary UI, physical history purge, callbacks, transfer, calendar integration and PC-off service remain unavailable. The current Wi-Fi bridge runs as a separate standard-user helper; app-level gateway startup is still disabled. The local app does not yet offer a reviewed startup switch. No Windows sign-in setting was changed.

## 7. Security and privacy notes

The app lowers its own elevated launcher token before running the actual desktop/backend. It does not change UAC, OS policy or another user's token. Runtime data stays in local AppData. Online database snapshots passed integrity checks. All 56 existing messages, the conversation, three scheduled jobs, two operator contacts and all three companion registration rows retained their pre-release records. Credential hashes/revocation fields stayed identical across the companion schema extension; no phone grant was expanded. The separate bridge exposes only enrollment, chat and device status.

## 8. Decisions and deviations

Preserved newer committed features and unrelated dirty work by integrating verified source rather than resetting the primary checkout. The installed launcher continues pointing at that primary working tree; feature commits remain recoverable on `codex/phone-receptionist`. Graceful native exit avoided process termination. Computer Use's indexed clicks reported missing input geometry; refreshed screenshot coordinates successfully opened the panel. The launcher wrapper itself exits before exposing a window, so the subsequently created pythonw window was selected and verified.

## 9. Proposed next phase ("Approved to continue?")

Continuous ordinary development remains approved. Add an exact, broker-confirmed app-level Wi-Fi startup control with its HUD and tests. Keep the existing gateway until an approved lifecycle handoff. Physical microphone testing, new APK permissions, phone grants, paid providers and external calls retain their applicable user controls.
