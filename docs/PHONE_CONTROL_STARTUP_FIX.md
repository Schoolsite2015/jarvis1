# Phone control startup diagnostics — JARVIS Mobile 0.4.1

Current outcome (2026-10-29): 0.4.1 is manually reported installed. The remaining startup blocker was a newly created pairing lacking its own app-control grant. After exact human approval, the real phone completed discovery, voice-routed YouTube launch and Home; the user confirmed YouTube and Home physically. See [real acceptance and current limitations](PHONE_CONTROL_REAL_ACCEPTANCE.md). The original build/handoff account below is preserved chronologically.

## 1. Summary

The user reports that confirming Start on 0.4.0 immediately leaves phone control off, with Accessibility enabled and app notifications enabled. Code review found that the one-second status refresh erased synchronous startup errors. Version 0.4.1 retains those errors across refresh and activity recreation, displays local readiness, and waits for Android to post the required visible notification before contacting the desktop. These changes are built and tested; the underlying physical-phone blocker and successful phone automation remain unverified.

The user explicitly approved this exact 0.4.1 APK on 2026-10-28. A verified temporary Wi-Fi download and QR were supplied; installation and physical acceptance are pending. The existing device grant remains enabled, and the actual native API currently reports no active session and zero tasks. Do not request the unchanged desktop grant again.

## 2. Files changed

- Android `ControlPresentation`: retain startup errors; clear on explicit retry or Stop.
- Android `ControlNotifications`, `ControlGuard`, `CredentialVault`: shared local prerequisite checks, user-driven notification settings, saved-credential presence without repeated decryption, and a notification/session gate.
- Android `PhoneControlActivity`, `PhoneControlService`, `app/build.gradle`: readiness/error UI, disabled Start with unmet prerequisites, a bounded notification wait, and version 0.4.1/code 6.
- `scripts/test_android_control.py`: compile production Java and test the new guards/presentation.
- `scripts/verify_phone_app_control.py`: bounded opt-in acceptance through the native API and real paired phone, refusing to run without an approved live session.
- Activation notes and raw evidence under `docs/evidence/phone-control-*` and `docs/evidence/phone-startup-*`.

## 3. How to run and verify

Approved APK: `%LOCALAPPDATA%\JARVIS\releases\android\jarvis-mobile-0.4.1-2e79bb66e225.apk`.

SHA-256: `2e79bb66e2257b25e9b916e5b16c6238d63a23918815b3441fe4e823823ce264`.

Signer SHA-256: `517234eed75e6dc6af942002c2528771fca7b4c2e619f91decd42fa241124250`, matching the existing development app. Install as an update, preserving app data. On the unlocked phone, open Phone control, inspect readiness, and manually review/start the timed session. If blocked, use the displayed prerequisite or retained error; do not re-pair or change permissions speculatively.

After the owner API confirms an active phone-started session, run `scripts/verify_phone_app_control.py --device-id 45f95b98-b20b-45fb-9183-dfbedd907b36 --action list_apps --deliveries 5` with the project virtual environment and root on `PYTHONPATH`. Then test the intended app launch and Home. Require a verified device receipt and independently inspect the physical phone. The script does not start sessions, grant permissions or replay effects.

## 4. Tests

Actual commands and output saved without reconstruction:

```text
.venv\Scripts\python.exe scripts\test_android_control.py
PASS production ControlGuard: 56 real JVM checks; session expiry/generation/stop, finite actions, Unicode identity and protected apps
```

These JVM checks include retained errors across ten status ticks/recreation, prerequisites, expiry/Stop and the visible-notification gate. They are not Android OS/UI tests.

```text
scripts\build_android.ps1 -Offline -WifiHost 192.168.31.31 -WifiPin 452295bec0eaff7cbd238e6adeb19cbe9279d99142c9a652122bc9b8f8fad2a9
PASS signed Android APK; exact INTERNET/notifications/full-screen-call-alert permissions; SHA256=2e79bb66e2257b25e9b916e5b16c6238d63a23918815b3441fe4e823823ce264
```

Android build/lint succeeded: 0 errors, 27 warnings. Production Java compiled. Existing SIM-policy checks ran only as an unchanged build regression gate.

Mandatory `scripts\test.ps1` ran before commit: 564 backend tests, 76 frontend tests and 54 robotics Python tests passed; secret scan, Ruff, mypy, production build and token hygiene passed. Two unrelated robotics browser suites failed with `ERR_CONNECTION_REFUSED` at their separate port-5173 page. The overall pipeline is not green. No robotics source or phase gate was changed. Backend device-protocol tests simulate device receipts; frontend tests mock protocol responses.

Real Wi-Fi delivery verification:

```text
PASS Wi-Fi APK bytes match the approved SHA-256; bytes: 112654
PASS directory/source listing unavailable (404)
```

Real owner API preflight:

```text
GET /companion/control HTTP 200
PHONE CMF Phone 1 (A015) grant= True active= False tasks= 0
```

Manual evidence: the user reports installed 0.4.0, enabled Accessibility, allowed notifications, and confirmed Start with control remaining off. These reports do not verify 0.4.1 installation or an executed phone action.

## 5. Evidence

Raw command output: `phone-startup-policy.txt`, `phone-startup-build.txt`, `phone-startup-fix-pipeline.txt`, `phone-startup-fix-snapshot.txt`, `phone-startup-primary-source.txt`, `phone-startup-poll-log.txt`, `phone-startup-wifi-handoff.txt`, `phone-startup-update-preflight.txt`. Earlier activation evidence includes `phone-control-approved-grant.txt`, `phone-control-after-local-stop.txt` and `phone-control-start-diagnostic.txt`. No active APK-download capability is committed.

Pre-change snapshots are under local AppData: `JARVIS\backups\phone-startup-fix-20261028-232556`, `phone-startup-primary-20261028-233542`, and `phone041-report-20261028-234320`. The Android-only delta was applied to the primary checkout after checks, preserving its index and unrelated changes. No desktop restart is required for this Java-only patch.

## 6. Not done / limitations / known issues

Physical 0.4.1 startup, notification behavior, real app discovery/launch/Home and phone Stop acceptance remain pending. A retained error will guide the next fix if startup still fails. The notification wait addresses an asynchronous-posting possibility; it is not proof that timing caused the reported failure. No matching poll entries were found in the inspected native log, which is not definitive evidence that no network request occurred.

The APK remains debug signed/debuggable. Lint warnings include untranslated UI strings. Existing functionality remains three finite actions; arbitrary taps, scrolling, typing, phone voice capture, messages, calls and file transfer are unimplemented. The two unrelated robotics browser failures are recorded above.

## 7. Security and privacy notes

No manifest permission, API route, grant scope, certificate pin, pairing secret or signing key changed. Keystore credential encryption is unchanged. The APK declares INTERNET, POST_NOTIFICATIONS and inherited USE_FULL_SCREEN_INTENT. This patch only opens supported Android settings for the user to review; it never grants OS access. No ADB app-ops/secure-settings write, root, firewall change, dialer change, forwarding, paid service or external communication was used.

Control remains manually started, visible, unlocked-phone-only and limited to 15 minutes. No handshake precedes notification visibility; Stop/expiry invalidate the wait. Existing password/protected-window checks, durable task claims, one-use leases and verified receipts remain enforced. The temporary standard-user Wi-Fi server serves only the approved signed binary, expires after 30 minutes, and has an owned graceful stop signal. Chat/pairing continues through the existing pinned TLS gateway.

## 8. Decisions and deviations

Fix the proven disappearing-error bug and share readiness checks between UI and execution before guessing at device settings. Reuse Android APIs and existing dependencies. Display saved pairing presence honestly rather than claiming the saved credential is still valid. Preserve explicit phone Start and the separate desktop grant.

API references: [notification settings](https://developer.android.com/reference/android/provider/Settings), [NotificationManager](https://developer.android.com/reference/android/app/NotificationManager), and [manual restricted settings](https://support.google.com/android/answer/12623953?hl=en). SIM/call-center work remains on hold.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development and this exact APK installation are already approved. Receive the user's installation/startup result, resolve any exact reported blocker, and complete real phone discovery/app launch/Home/Stop acceptance without expanding permissions. Do not ask again for the existing grant or this same artifact approval.
