# Android app control C — real Wi-Fi app control verified

## 1. Summary

Latest outcome (2026-10-29): real discovery, voice-routed YouTube launch and Home succeeded over encrypted Wi-Fi; the user physically confirmed YouTube and Home. Re-pairing had revoked the old approved identity, so the current identity received its own explicitly approved broker grant. The new desktop panel shows readable verified receipts and distinct pairing identities. See [the real acceptance report](PHONE_CONTROL_REAL_ACCEPTANCE.md) for current evidence, session-ending investigation and remaining Stop/microphone checks. Earlier activation notes below are historical.

Prepared JARVIS Mobile 0.4.0 (version code 5) and a secure desktop control channel for three generic actions: discover installed launcher apps, open an app by its discovered identity, and return Home. The user reports installation and manually enabled Accessibility; the exact desktop grant is verified enabled. A phone-started live session and physical phone actions are **not verified**. The existing Windows voice-to-PC slice is running and independently verified. SIM/call-center development remains on hold. The activation notes below are chronological; the latest startup-fix status supersedes earlier pending steps.

Activation update (2026-10-28): the user explicitly approved the reviewed 0.4.0 APK below. Do not ask for this same installation approval again. Its hash was rechecked and the existing standard-user temporary Wi-Fi download was verified against the exact approved bytes (201270 bytes); unknown paths return 404. A download link/QR was provided because ADB has no connected device. Phone installation is awaiting the user's confirmation. Accessibility enablement, the exact desktop phone-control grant and timed phone session are still separate manual steps.

Activation evidence: `phone-control-activation-backup.txt`, `phone-control-approved-download.txt`, `phone-control-native-preflight.txt`, `phone-control-native-restore.txt`, and `phone-control-activation-pipeline.txt`. The fresh pipeline again passed 564 backend, 76 frontend and 54 robotics Python tests; the two separate robotics browser suites failed. The temporary APK server serves only the selected signed binary and expires automatically; it does not serve pairing credentials or alter the firewall. Its active download capability is intentionally omitted from Git documentation/evidence.

Later activation update (2026-10-28): the user reports installing the update and supplied a phone screenshot of Android's Accessibility restricted-settings warning. Treat installation as manually reported, not ADB-verified. The temporary APK server received its own stop-file signal. On this continuation the idle desktop app closed normally, the existing installed EXE relaunched, and the actual Python child window was recovered (263928). `phone-control-native-api-ready.txt` records authenticated `/companion/control` **200**, the existing paired CMF device, and grant/session both **false**. Do not request another restart merely because the earlier preflight was 404. Native Settings navigation still encountered the Windows input guard, so the panel is not independently verified in that native window. Android permission enablement and the exact desktop grant remain pending.

The screenshot's restriction is handled only by the human through Android's documented per-app flow: Settings → Apps → JARVIS Mobile → More → Allow restricted settings, then return to Accessibility and review the service permission. No ADB app-ops/secure-settings command, root, Play Protect change or automated permission approval was used. Official reference: https://support.google.com/android/answer/12623953?hl=en . Accessibility grants broad screen/app access; the user must review that OS disclosure.

Permission/grant update: the user confirmed manual Accessibility setup and later supplied screenshots showing `Accessibility: enabled`. The user separately approved listing/opening apps and Home for paired device `45f95b98-b20b-45fb-9183-dfbedd907b36`. Exact broker ticket `appr-5e85e572a02f` was approved and consumed through the existing API; both requests returned 200 and a subsequent read verified the grant enabled. See `phone-control-grant-preview.txt` and `phone-control-approved-grant.txt`. Do not ask again for this unchanged grant. The user then reported accidentally pressing the phone's Stop button; `phone-control-after-local-stop.txt` confirms the grant remains true, session false and no recent tasks. The next step is the phone's manual Review/Start session, not re-pairing or permission reconfiguration. Actual phone actions remain unverified. `scripts/verify_phone_app_control.py` is prepared for bounded opt-in discovery/app launch/Home acceptance after a live session; its help/preflight has been checked, but no command was sent while the phone session was inactive.

## 2. Files changed

- `backend/phone_control.py`, `backend/api/phone_control.py`, `backend/tools/builtin/phone.py`: device-specific broker grants, timed sessions, durable task IDs, one-use leases and receipt verification.
- Existing app/auth/gateway/registry/operator/WebSocket modules: authenticated integration, target routing, global Stop and honest queued/completed status.
- `frontend/src/components/PhoneControlPanel.tsx`, companion panel/client and corresponding tests: reviewed grants, session status, app commands, recent receipts and Stop.
- Android `ControlGuard`, `PhoneControlService`, `PhoneControlActivity`, `ControlStopReceiver`, accessibility XML/description, manifest, version, API transport and main navigation: explicitly enabled, visible timed phone controls. No per-app command functions, coordinates or shell.
- `scripts/test_android_control.py`, `scripts/verify_phone_control_hud.py`, Android build checks, backend protocol tests, auth matrix and raw evidence.

## 3. How to run and verify

After explicit installation approval, install the exact APK below, preserve existing pairing, and have the user enable Accessibility and control notifications through Android's own UI. On desktop Settings → Android Companion → Phone app control, review and approve only the intended paired phone's grant. On the phone, review/start the visible 15-minute session. Test `Open YouTube on my phone`, `List apps on my phone`, and `Go home on my phone`. The desktop receipt must report device verification before claiming completion. Independently inspect the actual phone foreground app; ADB is optional development diagnostics, not the runtime channel.

Final APK: `%LOCALAPPDATA%\JARVIS\releases\android\jarvis-mobile-0.4.0-4d7771d97c07.apk`.

SHA-256: `4d7771d97c073df57c023e2c1bca4668c2f116f9cf91837f96dd1d4882d357e7`.

Signer SHA-256: `517234eed75e6dc6af942002c2528771fca7b4c2e619f91decd42fa241124250`, matching the previously verified installed app. Declared uses-permissions stay INTERNET, POST_NOTIFICATIONS and the inherited USE_FULL_SCREEN_INTENT; no microphone, contacts, call-log or direct-call permission. New optional service is protected by BIND_ACCESSIBILITY_SERVICE and requires manual Android enablement. Android's Accessibility grant is broad; disclosure explains that this build checks foreground identity/password markers and does not read/transmit screen text or passwords. Gestures are disabled in the packaged service metadata.

## 4. Tests

Actual commands/output:

```text
pytest -q -c backend/pyproject.toml backend/tests/test_phone_control.py backend/tests/test_device_routing.py backend/tests/test_companion.py backend/tests/test_companion_gateway.py backend/tests/test_auth.py
84 passed, 1 warning in 9.03s
```

The mandatory `scripts/test.ps1` completed with **564 backend, 76 frontend and 54 robotics Python tests passing**. Secret scan, Ruff, mypy, production build and token hygiene passed. The two robotics browser suites still failed because their separate port-5173 page was unavailable; no overall-green claim. The merged primary checkout passed **69** focused routing/control/gateway/auth tests and a production build. Android build/lint passed with **0 errors, 29 warnings**; its production Java control policy passed **33 real JVM checks**. Existing SIM broker regression checks ran as part of the unchanged build gate; no calling feature was activated.

Backend protocol tests exercise real SQLite, auth and confirmation with simulated device receipts; they are not Android OS tests. Frontend tests use mocked protocol responses. The real compiled browser HUD test used an explicitly named isolated development-device fixture, verified the exact grant preview/cancellation, and showed no actions enabled after cancel. It did not connect to the user's phone. The opt-in native speech script separately verified an actual Windows action, using generated speech rather than a human microphone recording.

## 5. Evidence

Raw files: `phone-control-focused-final.txt`, `phone-control-pipeline.txt`, `phone-control-apk-reviewed.txt`, `phone-control-reviewed-manifest.txt`, `phone-control-reviewed-accessibility.txt`, `phone-control-real-hud.txt`, `phone-control-primary-deployment.txt`, `phone-control-primary-build.txt`, `phone-control-primary-checks.txt`. Earlier candidate builds/failures are retained without editing them into passes.

Actual browser output:

```text
PASS real production HUD: authenticated paired fixture, exact grant preview, cancellation and disabled phone actions; zero page errors
PASS chat-only device cannot start control after cancellation
PASS isolated backend stopped gracefully; native JARVIS untouched
```

Screenshot: `%LOCALAPPDATA%\JARVIS\test-runs\phone-hud-f92b8be010d8427ea7d67e7a00e524a0\phone-control-grant-preview.png`. Source/index and consistent online database snapshots: `%LOCALAPPDATA%\JARVIS\backups\phone-control-20261028-212111`.

## 6. Not done / limitations / known issues

The subsequent normal restart succeeded: the real native control API returns 200 and the CMF grant is verified enabled. Native panel observation remains pending where concurrent Windows input prevented Computer Use. The user reports confirming Start with Accessibility and notifications enabled, but control remains off. No physical phone action has completed. Version 0.4.1 fixes disappearing startup errors and adds readiness/notification startup checks; its exact APK is approved and supplied over Wi-Fi, awaiting installation/startup results. See [the startup-fix report](PHONE_CONTROL_STARTUP_FIX.md) for current artifact, tests and evidence. No further desktop restart or unchanged grant approval is needed.

Phone microphone capture, screen viewing, back/scroll, taps, typing, notifications access, media control, file transfer and multi-step cross-device workflows remain unimplemented in this slice. Accessibility metadata may be unavailable; missing/ambiguous apps or unverified foreground state fail honestly. Only the first 25 installed apps are listed; an app can still be opened by its exact discovered label/package. Phone task claims stop at a 4096-entry bound; no automatic pruning/replay is implemented. Development APK is debug signed/debuggable, not a hardened store release. Warnings include hardcoded/untranslated UI strings. A user shortcut double-click retest is also outstanding; the installed EXE successfully launched through the Windows app route earlier.

## 7. Security and privacy notes

Chat pairing grants no app control. Separate exact T2 approval binds the device/current grant revision and finite actions; Turbo cannot bypass it. Every command uses the existing T1 ToolExecutor including Ask-Everything/taint checks, current grant/session checks and exact task content. Owner credentials never reach the phone. Only the paired-device poll path was added to the pinned TLS gateway; core backend stays loopback-only and owner control APIs stay outside the gateway.

Phone control is off by default and after process restart. Start is manual, notification-visible and limited to 15 minutes. Lock, disconnect, notification loss, Stop or grant changes end the session. Wi-Fi Stop has polling/network latency and is not claimed instantaneous. Stale session stops cannot cancel a newer session. Device receipts bind the exact device/session/task/lease, and a success without verification becomes uncertain. Lost leases are never replayed. Claim persistence precedes any Android side effect. Protected apps/password fields refuse actions; no screenshot, hidden recording, typing, contacts, call, message, settings change, root or security bypass is exposed. Existing dialer and forwarding stay unchanged.

## 8. Decisions and deviations

Ship a small phone app-control slice before arbitrary UI navigation. Reuse pairing, Keystore credentials and certificate pin; use Android launcher discovery and Accessibility foreground package verification instead of ADB runtime control or hardcoded app commands. Preserve legacy SIM component source but replace its main-screen shortcut with the current operator entry. Installation and actual permission enablement remain separate explicit human steps. No paid services, subscriptions, external communications or new dependency installation.

API basis: [Android AccessibilityService](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService) and [package visibility](https://developer.android.com/training/package-visibility).

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. Version 0.4.0 installation is manually reported complete, the native control API is live, and the exact device grant is enabled. The 0.4.1 startup-fix APK is separately approved and supplied; resolve the actual startup result, then physically verify discovery/app launch/Home/Stop. Native panel observation remains pending if the Windows input guard permits it. Do not restart SIM work.
