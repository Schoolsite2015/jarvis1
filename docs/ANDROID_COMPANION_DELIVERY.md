# Android companion pilot — 2026-10-26

The subsequent [private Wi-Fi delivery](COMPANION_WIFI_DELIVERY.md) adds Android 0.2.0 and a separate TLS gateway. This document records the original verified USB pilot; its Wi-Fi limitation is historical. Actual updated-phone Wi-Fi installation/verification remains pending as recorded in the newer report.

## 1. Summary

Read-only ADB inspection verified the user's CMF Phone 1 as manufacturer Nothing, model A015, Android 16/API 36, arm64-v8a, with microphone and telephony-calling hardware features. The user explicitly approved installation of the specific pilot APK, which installed and launched successfully. The user completed the desktop-confirmed code exchange manually. Real phone UI tests then displayed a live clock result and a local `llama3.2:3b` answer. The desktop companion panel is deployed alongside the committed memory/document milestone 3; unrelated original robotics work is preserved.

## 2. Files changed

`android/` contains the native activity, loopback-only HTTP client, Keystore credential vault, manifest/privacy rules, icon/theme, and pinned Gradle wrapper. `backend/companion.py` and `backend/api/companion.py` implement broker-approved pairing, scoped authentication, system clock/local-model chat, and revocation. Middleware permits device credentials only on the named companion routes. Global desktop stop cancels companion requests. Added the desktop panel, API client methods, tests, build/verification scripts, and authentication matrix entries.

## 3. How to run and verify

Build on Windows with JDK 17 and Android SDK platform/build-tools 36:

```powershell
& scripts\build_android.ps1 -Offline *>&1 | Tee-Object -FilePath docs\evidence\companion-apk-verification.txt
```

Omit `-Offline` for an initial build if dependencies are not cached. The script validates signing and the manifest, permits only the INTERNET permission, and copies a hash-named APK to `%LOCALAPPDATA%\JARVIS\releases\android`. It never installs it. Signing keys, credentials, databases, and device screenshots are not committed.

The approved APK `jarvis-mobile-0.1.0-622851c10cfc.apk` is installed on the authorized phone. SHA-256: `622851c10cfc04c674f302b72d0842028631ea22d5b6271295cd648c1cfd5f03`. Installation reported `Success`; launch reported `Status: ok`. The Windows checkout was rebuilt and the installed JARVIS launcher reopened normally after its previous process exited. `adb -s SERIAL reverse tcp:8000 tcp:8000` is configured. The Android pilot connects only to `127.0.0.1:8000` through that development tunnel. It is not a standalone Wi-Fi/LAN or remote-access release.

In desktop Settings → Android Companion, review pairing for the exact device label and confirm the chat-only grant. Enter the one-use six-digit code in the Android app within 120 seconds. Five wrong guesses invalidate it. Check connection, ask “What time is it?”, then try a text question. Review and confirm revocation on desktop; subsequent device requests must return 401. Re-pairing requires a new desktop-confirmed code. Keep ADB connected and Windows JARVIS running.

## 4. Tests

- **Unit/integration with real isolated SQLite and mocked model transport:** 15 focused tests passed, including auth-matrix coverage, exact broker arguments, denial/expiry, code replay and concurrent exchange, five-guess cutoff, scoped credentials, durable revocation, real clock, mocked-model dispatch, and global cancellation. Ruff and Mypy passed (152 files).
- **Mocked HUD integration:** two tests cover review/confirmation before code display and revocation failures; an expired/failed approval can be dismissed without trapping the user in its dialog.
- **Real desktop end-to-end:** the production build and real authenticated HTTP endpoints paired a test device through the HUD, rejected code reuse and unauthorized desktop access, returned the real system clock and a real `qwen3:0.6b` explanation of RAM, restored the credential in a fresh backend process, then revoked it through the HUD and immediately rejected the old token. Both processes exited normally; zero uncaught browser errors. No phone is simulated or claimed in this test.
- **Android build:** `assembleDebug`, `lintDebug`, APK signature verification, package/permission inspection, and hash-preserving release copy passed. Android lint reports zero errors and 17 localization warnings; these are not hidden by a lint baseline.
- **Physical phone / manual pairing:** the user approved installation and manually confirmed pairing and entered its masked code. The device list and phone UI confirmed the chat-only grant. Foreground-checked own-app UI automation typed/sent two authored questions. The phone displayed a live system-clock answer at **07:05:10 PM local**, then a real `llama3.2:3b` explanation of RAM. The restored app successfully checked its connection after Activity relaunch. This does not establish cold-process/phone-reboot persistence or hardware-backed Keystore operation. No credential was extracted for verification. Phone screenshots were visually inspected and remain in local AppData.
- **Full existing pipeline:** executed `scripts\test.ps1`. It reported **430 passed, four failed** backend tests; all four failures were in robotics model listing/worker stress (HTTP 500 and worker timeouts). **56 frontend tests passed**, and isolated robotics Python tests passed. Both robotics browser suites could not connect to their expected web server. The run also caught two new unused React imports; those were fixed and the production TypeScript/build gate then passed separately. The full pipeline remains failed; raw output is preserved. The final 15 focused tests include two additional persistence/concurrency cases added after that full run's collection.
- **Final merged pipeline:** after merging committed document ingestion M3, `companion-deployment-pipeline.txt` records **452 backend tests passed**, **60 frontend tests passed**, Ruff/Mypy (159 files), production build/token hygiene and robotics Python tests passed. Both robotics browser suites still failed to connect to port 5173, so the overall pipeline remains failed. The deployed Windows checkout additionally passed its production build and 36 focused companion/auth/WebSocket tests. No robotics source was changed in this milestone.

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

Installed-device/deployment evidence: `companion-phone-install.txt`, `companion-phone-paired.txt`, `companion-phone-clock.txt`, `companion-phone-ai.txt`, `companion-phone-audit.txt`, `companion-native-deployment.txt`, `companion-deployment-preflight.txt`, `companion-primary-build.txt`, `companion-primary-auth-tests.txt`, and the final merged pipeline. The independent read-only SQLite audit check confirmed both completed requests from the paired device without extracting its credential. The opt-in `scripts/verify_phone_companion.py --serial SERIAL --check ai` reproduces an own-app test; it refuses masked fields, preserves existing drafts, and stops if another app is foreground. The phone evidence includes `PASS real phone UI request and displayed result` followed by the real answer. Screenshots: `%LOCALAPPDATA%\JARVIS\development-evidence\phone\clock-result.png` and `ai-result.png`.

## 6. Not done / limitations / known issues

Automatic ADB reconnection, independent LAN/TLS gateway, voice capture, mobile notifications, task synchronization, computer automation from the phone, call initiation, call handling, and persistent mobile conversation history are not implemented. Android conversations remain in the current activity session (including rotation); requests contain a single text turn. The pilot can retain its initial pairing instruction in the transcript after restoring a credential, even while the live connection status correctly reports connected; the real messages still work. The UI currently displays technical source labels `system_clock`/`local_model`. These cosmetic issues need a later reviewed APK update. There is no claim that a telephony hardware feature enables AI audio injection or cellular call recording. Existing robotics failures remain open behind their separate phase gates.

## 7. Security and privacy notes

The Windows listener stays on loopback. The Android client follows no redirects and permits HTTP only to the loopback tunnel; arbitrary network endpoints are not configurable. Desktop credentials are never given to the phone. Per-device 256-bit random credentials are hashed on Windows and AES-GCM encrypted using an app-specific Android Keystore key on Android. Cloud backup and device transfer are excluded; no extra sensitive Android permissions are requested. No hardware-backed-key claim is made before a physical-device test.

Before desktop integration, a consistent online SQLite backup passed `integrity_check=ok`; original source/index/unstaged-change backups are under local AppData. The approved APK's hash was rechecked before installation. Masked pairing-code entry was performed by the user, not automated. Foreground safety guards stopped attempted phone UI checks when another application was active; no unrelated screen was captured. The paired phone remains authorized for chat only; it was not revoked after its successful checks.

Pairing and revocation each require exact T2 broker approval, with no scoped-trust bypass. Pairing codes are one-use, time-limited and guess-limited. Revocation is durable and cancels active requests. Global desktop stop cancels companion model work and blocks new chat/enrollment; status remains readable. Audit logs record action/source and text length rather than message bodies or credentials. SQLite snapshots precede device enrollment/revocation changes. No phone content, contacts, messages, recordings, or credentials were inspected; no external messages/calls were sent.

## 8. Decisions and deviations

Used native Java/platform views to keep the first pilot free of runtime framework dependencies and reuse the installed JDK/SDK. AGP 8.13.0, Gradle 8.13 (official distribution checksum pinned), build-tools 36.0.0, and target/compile SDK 36 are explicit. See [Android's compatibility notes](https://developer.android.com/build/releases/agp-8-13-0-release-notes) and [Keystore documentation](https://developer.android.com/privacy-and-security/keystore).

Chose the existing authorized ADB transport for the first connection, preserving the project's loopback-only backend rule. A broader LAN gateway needs its own secured design and testing. Device records use a separate local SQLite store to avoid conflicting with the concurrent main-memory schema work. Runtime capabilities are reported from actual device/provider checks; no fake assistant replies or model availability are shipped.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. Continue with mobile usability and an opt-in voice/reminder milestone, with matching desktop controls and security tests. Any new APK installation or sensitive phone permission requires its applicable approval. Standalone LAN transport and cellular calling remain separate work; installation and pairing did not authorize calls, messages, or additional phone permissions.
