# JARVIS desktop milestone — 2026-10-26

## 1. Summary

A working Windows desktop slice is installed on this computer. The JARVIS desktop shortcut opens a native WebView2 window, starts/reuses authenticated local services, and connects automatically to the production dashboard. The main workspace uses charcoal, warm silver, and champagne/amber accents. Robotics loads only when its workspace is opened.

Verified functionality includes local streaming AI chat, live system/time commands, Calculator and installed Store WhatsApp launch, persistent conversation restoration, and a reminder that was saved and delivered exactly once. The user independently confirmed the actual microphone heard a spoken command and answered it. Automated speech verification separately uses Windows-generated audio through real Whisper transcription and command dispatch.

## 2. Files changed

- `backend/desktop/`, desktop requirements, launch/build/package scripts, and `Launch JARVIS.vbs`: native lifecycle, authenticated assets/bridge, tray controls, icon, and executable launcher.
- `frontend/src/App.tsx`, conversation/overview/desktop-preferences components, styles, bootstrap and WebSocket hook: functional desktop workspace, reminder visibility, lazy robotics loading, recording controls and cancellation.
- Assistant commands, application launcher, tool executor/registry, scheduler, speech, conversation storage, and API wiring: real command execution, Store identity discovery, process verification, UTC scheduling, history restoration, and approval resumption.
- Tests and test runner: isolated runtime data/secrets, network isolation for frontend unit tests, microphone cancellation, startup tickets, Store launch safety, and timezone regression checks.
- `README.md`, `docs/API_AUTH_MATRIX.md`, this report, and raw `docs/evidence/desktop-*.txt` output.

The repository already had substantial uncommitted robotics work. Those product changes are preserved and excluded from this desktop commit. The robotics acceptance scripts' generated screenshots/logs now go outside OneDrive. Their existing diagnostic authentication output is redacted in the working tree.

## 3. How to run and verify

Double-click **JARVIS** on the Windows desktop, or run `%LOCALAPPDATA%\JARVIS\application\JARVIS.exe`. The repository fallback is `Launch JARVIS.vbs`.

Try:

- “What's happening on my computer?”
- “What time is it?”
- “Open calculator”
- “hey, open whatsapp”
- “Remind me in 5 minutes to take a break”

Tap the microphone to start recording and tap again to transcribe/send. The recording indicator remains visible. Emergency stop cancels audio capture/playback and active commands. The Windows-wide emergency hotkey is **Ctrl+Alt+Shift+K**; **Ctrl+Shift+K** is the in-window shortcut.

Use the system tray's **Hide dashboard**/**Show JARVIS** controls for background reminders. Closing the native window quits JARVIS. Scheduled reminders recover according to the existing missed-run policy on the next launch.

**Settings → Advanced → Windows desktop** shows actual sign-in startup state. Enabling/disabling it creates a T4 approval ticket. Review its exact HKCU target in Home/Activity before approving. Startup was not enabled by development automation.

Rebuild with `scripts\build-desktop.ps1` and `scripts\package-desktop.ps1`. The executable is a local, unsigned, project-backed launcher: it needs this checkout and `.venv`. It is not a self-contained installer.

## 4. Tests

- **Unit/mocked integration:** bootstrap origin restrictions; GET/HEAD asset authentication; malicious/unapproved app identifiers; Store package identity filtering; argument lists; launch failure without a verified process; emergency stop; exact single-use startup tickets; UTC and legacy-offset reminders; microphone double-click/late-permission cancellation; UI rendering and command callbacks.
- **Real integration/end-to-end:** installed launcher; authenticated API/WebSocket; production React UI; local Ollama streamed answer; OS system metrics/time; Calculator process; WhatsApp Store package identity; scheduler/HUD delivery with `fire_count=1`; persisted conversation after reload; actual startup-state read in Settings; native SAPI WAV synthesis and real Whisper transcription.
- **Manual:** native window visually inspected; the user reported “It heard me and answered” after the actual microphone test.
- **Regression:** the complete `scripts\test.ps1` pipeline was executed: 333 backend tests and 37 frontend tests passed, along with Ruff, Mypy (133 source files), production build, token hygiene, and robotics viewer acceptance. The mesh accuracy acceptance script failed (`Expected step count 770, got 835`); the overall pipeline therefore returned failure. Raw output is in `docs/evidence/desktop-pipeline.txt`.

An isolated export of the desktop commit's staged source also built successfully and passed the desktop backend tests, independently of the user's uncommitted robotics changes (`desktop-staged-build.txt`, `desktop-staged-tests.txt`).

## 5. Evidence

Raw evidence was captured directly from commands with `*>&1 | Tee-Object -FilePath ...`; these logs are not reconstructed reports.

```powershell
& scripts/test.ps1 *>&1 | Tee-Object -FilePath docs/evidence/desktop-pipeline.txt
$env:PYTHONPATH = (Get-Location).Path
.venv/Scripts/python.exe -u scripts/verify_desktop.py *>&1 | Tee-Object -FilePath docs/evidence/desktop-real-e2e.txt
```

The actual end-to-end output includes:

```text
PASS real conversation command 'hey, open whatsapp': Store package process independently verified
PASS real persistent reminder: saved, fired through scheduler/HUD, fire_count=1
PASS conversation restored from persistent storage after UI reload
PASS real desktop preferences UI: startup state read; no setting change requested
PASS native Windows TTS WAV synthesis: 76970 bytes
REAL generated-speech transcription: What time is it?
```

Other focused logs: `desktop-launch-tests.txt`, `desktop-safety-tests.txt`, `desktop-regressions.txt`, `desktop-auth-regressions.txt`, `desktop-frontend-tests.txt`, `desktop-build.txt`, `desktop-package.txt`, `desktop-types.txt`, and `desktop-platform.txt`.

UI screenshots are under `%LOCALAPPDATA%\JARVIS\development-evidence\`, outside OneDrive. They are actual application renders. No inference throughput claim is made; a dedicated tokens/second hardware benchmark is still pending.

## 6. Not done / limitations / known issues

- This is the desktop vertical slice, not the complete master roadmap. Android application/pairing, cellular call initiation/handling, and VoIP are not implemented in this milestone. The user's phone description is interpreted as CMF Phone 1 by Nothing; Android version is still unverified. No authorized Android device was connected during verification.
- The installer is not self-contained or signed. Moving/removing this checkout or its environment requires rebuilding/reconfiguring the launcher.
- Push-to-talk is verified. Background wake-word capture and a complete hands-free loop are not delivered here.
- The existing robotics mesh/button acceptance test assumes an exact step delta while live auto-stepping is active and still fails. Robotics viewer acceptance passed in the final pipeline. The whole repository is not declared release-clean.
- Legacy panels remain available; the main workspace and common design tokens received the visual overhaul.
- General app launches are restricted to enabled allowlisted apps. Store fallback currently covers the installed WhatsApp package. Launch verification reports a bounded failure if the expected app process cannot be observed.

## 7. Security and privacy notes

Backend and native asset/IPC servers bind to loopback. API credentials are obtained through the restricted native bridge at runtime and are absent from production JavaScript bundles. UI assets require a per-launch HttpOnly capability cookie. Authentication values are excluded/redacted from logging.

Startup writes require a non-bypassable T4 broker ticket, save a pre-change snapshot, and verify the resulting registry value. No administrator access, Windows sign-in startup enablement, external messages, calls, purchases, or paid inference were performed.

Runtime data, speech weights, browser automation profile, screenshots, and backups default to local AppData. Existing user profiles/data were preserved. Early legacy API tests had inserted sample records into the live database; those specifically identified test-created records were reversibly quarantined after a consistent SQLite backup. Collection-time and pipeline-wide test isolation now prevent recurrence. The archive is `%LOCALAPPDATA%\JARVIS\development-backups\owned-test-records.json`; the corresponding consistent database backup is in the same directory.

The existing application may fetch user-configured weather/search data and labels outbound requests. Speech and the verified conversation model run locally. WhatsApp verification only launched the installed app and queried its OS package identity; no conversation content was read or sent.

## 8. Decisions and deviations

The approved continuous-delivery workflow replaced the ordinary phase-stop gate; sensitive-action approvals and robotics gates remain intact. Working APIs, permission broker, persistence, scheduler, cognition and robotics were reused. The desktop host uses WebView2 through pinned pywebview dependencies rather than shipping another Chromium runtime.

Fixed concrete defects: premature AI-ready text; audio mislabeled as WAV; microphone stop/race handling; test requests reaching the live backend; credential-bearing diagnostics; model selection overwritten on discovery; “Python” matching the “yt” YouTube abbreviation; local/UTC timestamp string comparisons delaying reminders; generic approved tools not resuming; and Store WhatsApp discovery/process verification.

Windows app identity and verification follow Microsoft's [AUMID discovery](https://learn.microsoft.com/en-us/windows/configuration/store/find-aumid) and [GetPackageFamilyName](https://learn.microsoft.com/en-us/windows/win32/api/appmodel/nf-appmodel-getpackagefamilyname) interfaces. The executable launcher restores DLL lookup before invoking external Python, per [PyInstaller's Windows subprocess guidance](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#launching-external-programs-from-the-frozen-application).

## 9. Proposed next phase ("Approved to continue?")

Ordinary development continuation is already approved. Next priorities are broader supported Windows app discovery and task verification, voice interruption/usability, and a self-contained desktop distribution. Android implementation must use the actual phone model/version and a user-confirmed pairing process. Robotics phase gates remain unchanged.
