# Android companion pilot — 2026-10-26

## 1. Summary

Read-only ADB inspection verified the user's CMF Phone 1 as manufacturer Nothing, model A015, Android 16/API 36, arm64-v8a, with microphone and telephony-calling hardware features. Built a native Android text-chat pilot and a desktop Settings → Android Companion panel. The APK is prepared for explicit installation approval; it has not been installed or tested on the phone. The production desktop flow was tested against isolated real backend processes, SQLite, and Ollama.

## 2. Files changed

`android/` contains the native activity, loopback-only HTTP client, Keystore credential vault, manifest/privacy rules, icon/theme, and pinned Gradle wrapper. `backend/companion.py` and `backend/api/companion.py` implement broker-approved pairing, scoped authentication, system clock/local-model chat, and revocation. Middleware permits device credentials only on the named companion routes. Global desktop stop cancels companion requests. Added the desktop panel, API client methods, tests, build/verification scripts, and authentication matrix entries.

## 3. How to run and verify

Build on Windows with JDK 17 and Android SDK platform/build-tools 36:

```powershell
& scripts\build_android.ps1 -Offline *>&1 | Tee-Object -FilePath docs\evidence\companion-apk-verification.txt
```

Omit `-Offline` for an initial build if dependencies are not cached. The script validates signing and the manifest, permits only the INTERNET permission, and copies a hash-named APK to `%LOCALAPPDATA%\JARVIS\releases\android`. It never installs it. Signing keys, credentials, databases, and device screenshots are not committed.

After the user approves the specific APK installation, integrate the companion changes into the Windows checkout while preserving the concurrent memory/robotics changes, rebuild/relaunch the desktop normally, install on the authorized device, and configure `adb -s SERIAL reverse tcp:8000 tcp:8000`. The Android pilot connects only to `127.0.0.1:8000` through that development tunnel. It is not a standalone Wi-Fi/LAN or remote-access release.

In desktop Settings → Android Companion, review pairing for the exact device label and confirm the chat-only grant. Enter the one-use six-digit code in the Android app within 120 seconds. Five wrong guesses invalidate it. Check connection, ask “What time is it?”, then try a text question. Review and confirm revocation on desktop; subsequent device requests must return 401. Re-pairing requires a new desktop-confirmed code. Keep ADB connected and Windows JARVIS running.

## 4. Tests

- **Unit/integration with real isolated SQLite and mocked model transport:** 15 focused tests passed, including auth-matrix coverage, exact broker arguments, denial/expiry, code replay and concurrent exchange, five-guess cutoff, scoped credentials, durable revocation, real clock, mocked-model dispatch, and global cancellation. Ruff and Mypy passed (152 files).
- **Mocked HUD integration:** two tests cover review/confirmation before code display and revocation failures; an expired/failed approval can be dismissed without trapping the user in its dialog.
- **Real desktop end-to-end:** the production build and real authenticated HTTP endpoints paired a test device through the HUD, rejected code reuse and unauthorized desktop access, returned the real system clock and a real `qwen3:0.6b` explanation of RAM, restored the credential in a fresh backend process, then revoked it through the HUD and immediately rejected the old token. Both processes exited normally; zero uncaught browser errors. No phone is simulated or claimed in this test.
- **Android build:** `assembleDebug`, `lintDebug`, APK signature verification, package/permission inspection, and hash-preserving release copy passed. Android lint retains localization warnings; these are not hidden by a lint baseline. Native UI, Keystore operation, and networking on the physical device remain unverified until installation approval.
- **Full existing pipeline:** executed `scripts\test.ps1`. It reported **430 passed, four failed** backend tests; all four failures were in robotics model listing/worker stress (HTTP 500 and worker timeouts). **56 frontend tests passed**, and isolated robotics Python tests passed. Both robotics browser suites could not connect to their expected web server. The run also caught two new unused React imports; those were fixed and the production TypeScript/build gate then passed separately. The full pipeline remains failed; raw output is preserved. The final 15 focused tests include two additional persistence/concurrency cases added after that full run's collection.

## 5. Evidence

```powershell
& scripts\test.ps1 *>&1 | Tee-Object -FilePath docs\evidence\companion-pipeline.txt
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -u scripts\verify_companion.py *>&1 | Tee-Object -FilePath docs\evidence\companion-real-hud-restart.txt
```

Actual output includes:

```text
PASS real HUD exact pairing approval; one-use exchange; device credential cannot access desktop status
PASS device credential survived a full backend process restart
PASS real HUD revocation; the old device credential is immediately rejected
PASS two distinct backend processes; graceful shutdown; zero uncaught browser errors
```

Other raw logs: `companion-device-capabilities.txt`, `companion-focused.txt`, `companion-hud-tests.txt`, `companion-frontend-build.txt`, `companion-apk-verification.txt`, and `companion-release-security.txt`. The HUD screenshot is `%LOCALAPPDATA%\JARVIS\development-evidence\companion-revoked.png`; isolated logs/databases are under local AppData. The release verification log records the exact final APK path and SHA-256.

## 6. Not done / limitations / known issues

No physical-phone installation/UI test yet, automatic ADB reconnection, independent LAN/TLS gateway, voice capture, mobile notifications, task synchronization, computer automation from the phone, call initiation, call handling, or persistent mobile conversation history. Android conversations remain in the current activity session (including rotation); requests contain a single text turn. There is no claim that a telephony hardware feature enables AI audio injection or cellular call recording. Existing robotics failures remain open behind their separate phase gates. Concurrent Windows memory work is preserved in its existing checkout.

## 7. Security and privacy notes

The Windows listener stays on loopback. The Android client follows no redirects and permits HTTP only to the loopback tunnel; arbitrary network endpoints are not configurable. Desktop credentials are never given to the phone. Per-device 256-bit random credentials are hashed on Windows and AES-GCM encrypted using an app-specific Android Keystore key on Android. Cloud backup and device transfer are excluded; no extra sensitive Android permissions are requested. No hardware-backed-key claim is made before a physical-device test.

Pairing and revocation each require exact T2 broker approval, with no scoped-trust bypass. Pairing codes are one-use, time-limited and guess-limited. Revocation is durable and cancels active requests. Global desktop stop cancels companion model work and blocks new chat/enrollment; status remains readable. Audit logs record action/source and text length rather than message bodies or credentials. SQLite snapshots precede device enrollment/revocation changes. No phone content, contacts, messages, recordings, or credentials were inspected; no external messages/calls were sent.

## 8. Decisions and deviations

Used native Java/platform views to keep the first pilot free of runtime framework dependencies and reuse the installed JDK/SDK. AGP 8.13.0, Gradle 8.13 (official distribution checksum pinned), build-tools 36.0.0, and target/compile SDK 36 are explicit. See [Android's compatibility notes](https://developer.android.com/build/releases/agp-8-13-0-release-notes) and [Keystore documentation](https://developer.android.com/privacy-and-security/keystore).

Chose the existing authorized ADB transport for the first connection, preserving the project's loopback-only backend rule. A broader LAN gateway needs its own secured design and testing. Device records use a separate local SQLite store to avoid conflicting with the concurrent main-memory schema work. Runtime capabilities are reported from actual device/provider checks; no fake assistant replies or model availability are shipped.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. Obtain explicit T4 approval to install the concrete signed pilot APK on the connected CMF Phone 1; then complete desktop integration, physical-phone launch/pair/chat/relaunch/revocation verification, and save its evidence. Installation consent is distinct from pairing consent and does not authorize calls, messages, or additional phone permissions.
