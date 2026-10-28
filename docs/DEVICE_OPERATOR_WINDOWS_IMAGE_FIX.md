# Windows image identity — real native acceptance repair

## 1. Summary

The installed native app is running with the updated device routing. Testing its actual restricted-user process exposed a bug missed by elevated isolated integration: `psutil` returned `\Program Files\Google\Chrome\Application\chrome.exe` without a drive, so the exact identity comparison missed an existing Chrome window and launch verification timed out. The generic observer now queries the OS's full Win32 image path with limited read rights when metadata is incomplete. It does not guess a drive or trust an executable basename.

## 2. Files changed

`backend/operator/native_windows.py`, `backend/tools/application_launcher.py`, `backend/tests/test_process_image.py`, `scripts/verify_native_device_voice.py`, this report and raw evidence. No new endpoint, dependency or permission.

## 3. How to run and verify

JARVIS is currently open. Say/type `Open Chrome on my PC`; the native conversation shows PC, completed and the stable task ID. Developer acceptance against the already-running app:

```powershell
$env:PYTHONPATH=(Get-Location).Path
.venv\Scripts\python.exe scripts\verify_native_device_voice.py *>&1 | Tee-Object -FilePath docs\evidence\device-routing-native-voice-recheck.txt
```

This uses generated Windows speech through the real native WebSocket/ASR/operator path. It reuses Chrome and never closes user windows. It is not a physical microphone recording.

## 4. Tests

`pytest -q -c backend/pyproject.toml backend/tests/test_process_image.py backend/tests/test_application_launcher.py backend/tests/test_device_routing.py backend/tests/test_operator_reliability.py` → `57 passed, 1 warning in 2.86s`. OS query mocks verify limited rights, handle closure, no identity guessing, and refusal of a different drive/same basename. Real restricted-user probes and native integration are separate evidence. Ruff and mypy passed; the mandatory full pipeline is recorded in `device-launch-image-pipeline.txt`.

The full pipeline completed: **550 backend tests, 73 frontend tests and 54 robotics Python tests passed**, as did secret scanning, Ruff, mypy, production build and bundle-token hygiene. Its two robotics browser suites failed because the separate port-5173 robotics development page was unavailable. No robotics code or phase gates were changed, and the overall pipeline is not claimed green.

## 5. Evidence

The real native command recognized `Open Chrome on my PC.` in 0.892 seconds for 2.354 seconds of generated audio. Actual output:

```text
PASS native voice task dd87cd78-79de-4a82-9abe-e38ed5ff1afa run run-699a3c14f6 completed on pc
PASS independent native Chrome window observation [985056] -> [985056]
```

Native UI inspection independently showed `PC`, `completed`, `Task dd87cd78` and the success reply. Actual screenshot: `%LOCALAPPDATA%\JARVIS\development-evidence\device-routing-native-completed.png`. Read-only probes `device-launch-observation-probe.txt` and `device-launch-image-api-probe.txt` captured the missing-drive metadata and the OS's correct full path. `device-launch-image-restricted.txt` verified existing Chrome from a restricted child without launching. Initial failed native voice/privilege probes are retained; they were not rewritten as successes.

`device-launch-image-deployment.txt` records online backups of all three runtime databases and source/index preservation. `device-routing-native-data-preserved.txt` reports all database integrity checks passing and unchanged user message/conversation/contact/device row counts across restart. Runtime records and secrets were preserved.

## 6. Not done / limitations / known issues

The reported shortcut failure's original cause was not established. Its target/configuration/imports were valid; launching the existing EXE through the Windows app API produced the real child JARVIS window and working listeners. That API reports a launcher-window timeout because the temporary EXE delegates to Python; recovery selected the actual returned Python window without repeating the launch. A user double-click retest is outstanding. No launcher replacement was installed. Generic PC screen navigation and Android control are still pending. Do not claim that physical Hindi/Hinglish recognition, phone actions or all universal workflows passed.

## 7. Security and privacy notes

Only `PROCESS_QUERY_LIMITED_INFORMATION` and `QueryFullProcessImageNameW` with Win32-path flag 0 are used. No elevation, process-memory read, security control change, token theft or filename-only matching. The real JARVIS token has medium integrity and Administrators as deny-only, with no enabled Administrators authority. The restricted token's inherited `TokenElevation` field is still true; the initial probe incorrectly expected it to be false. The later probe records the effective group/integrity state honestly. Existing `is_administrator()` and the real child test verify lack of effective administrator membership.

## 8. Decisions and deviations

Fix native verification before starting phone controls. Preserve strict canonical identity and app allowlists, one launch per task, timeouts and independent postconditions. The Windows app API successfully launched the existing installed EXE after automatic review blocked the shell-based Start-Process route; no blocked shell retry, policy modification or replacement binary was used. The idle app was closed normally for the source update, with no forced process termination.

API basis: [Microsoft QueryFullProcessImageNameW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew).

## 9. Proposed next phase ("Approved to continue?")

Continue ordinary authorized development into scoped Android app discovery/launch with an explicitly enabled, timed phone control session and user-enabled Accessibility. Build and review the APK before requesting installation approval. Keep SIM work on hold and Google Phone unchanged.
