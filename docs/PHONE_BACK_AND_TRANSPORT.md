# Scoped phone Back and Wi-Fi transport hardening — 2026-10-29

## 1. Summary

Back now has real verified receipts on the user's CMF Phone 1 with JARVIS Mobile 0.5.2. Two generated-speech Calculator → Back trials completed; the user watched the requested repeat and confirmed both effects without manual navigation. The durable receipts record Calculator changing to JARVIS Mobile with different package/window identities. Existing grants retain discovery/open/Home; Back requires an exact broker-approved scope expansion and a phone session advertising that capability. The approved current pairing remains `5b9045ae-2f32-4e5b-86e7-cc75e2dc91ee` with its four-action grant.

The initial 0.5.0 acceptance failed before dispatch because the phone session went off. The user reported `Control stopped - timeout` about 20–30 seconds after Start, distinct from the service's 15-minute expiry message. Thirty-five local owner-status checks had a 16 ms median and 31 ms maximum; these do not measure the phone Wi-Fi path or establish the timeout cause. With user-reported 0.5.1 installed, 61 owner checks observed one continuously fresh session for 61.7 seconds. The original short timeout did not recur during that bounded test; uninterrupted 15-minute operation is not claimed.

The deployed transport caches the endpoint/pin-specific TLS factory, reports timeout stages, rejects stale session responses, and pools at most four gateway upstream connections with a four-second control deadline and no retries. The native process had started after the reviewed source change; source matched after newline normalization. Real LAN TLS pin/address checks passed, and root/invalid device credentials were rejected. No extra native restart was required in this follow-up.

On 0.5.1, Calculator verified but Back returned uncertain although the user reported leaving Calculator. Version 0.5.2 invalidates the service cache on API 33+, refreshes root observations and waits through unavailable transition roots within the existing deadline. Protected windows still fail closed. The same physical test then produced verified window changes twice. This is evidence for the correction as a whole, not an isolated proof of which stale-observation mechanism caused the first miss.

## 2. Files changed

- `backend/phone_control.py`, `backend/api/phone_control.py`, phone tool schema/tests: exact action scopes, legacy-grant migration/backup, session capabilities and enforcement.
- `backend/companion_gateway.py` and tests: lifespan-bound connection pool, rejected cookies, per-request authorization, bounded control forwarding and redacted failure categories.
- Android service/guard/API, new `TransportIdentityCache.java`, activity text, strings and version: single Back effect with fresh window-change verification, bounded transition observation, cached pinned transport, generation checks and useful timeout messages. Permissions are unchanged.
- Frontend API/panel/tests: explicit add/remove Back review, exact allowed-action display, capability-aware buttons and readable verified receipts.
- Android build/check scripts, physical acceptance helper, compiled-HUD acceptance helper, auth matrix, this report, historical acceptance update and raw evidence.

## 3. How to run and verify

Use the existing JARVIS shortcut and pairing. The approved current scope is `list_apps`, `launch_app`, `navigate_home`, `navigate_back`; it needs no repeat approval. On the unlocked phone, manually Start Phone control's visible 15-minute session. In desktop Home, type a command or tap the microphone, speak, then tap again to send. Examples: `Open Calculator on my phone`, `Go back on my phone`, `Go home on my phone`. Keep the phone unlocked. A changed package/window can verify Back; a same-window result remains uncertain and is never retried automatically. Session Stop preserves the grant; restarting or unlocking does not silently start another session.

The user approved and reported installing `%LOCALAPPDATA%\JARVIS\releases\android\jarvis-mobile-0.5.2-4c9ba5c27a2f.apk`, SHA-256 `4c9ba5c27a2f49921a45fc444f239abfd7a26bc06885b848495910b21328b2a7`, 119306 bytes, version code 9. Signing certificate, Wi-Fi pin and permissions match the earlier installation. The new physical receipt format also demonstrates the corrected verifier running. The prior 0.5.1 APK is retained unchanged. Both temporary download shares stopped through their owned signals; port 8765 was no longer listening.

## 4. Tests

Commands used, with representative actual output retained in the raw files:

```text
scripts\test.ps1
574 passed, 1 warning in 171.35s
Test Files  17 passed (17)
Tests  86 passed (86)
Ran 54 tests in 19.886s
[FAIL] Robotics real path mesh accuracy suite failed.
[FAIL] Robotics Cluster R3.1 Viewer v2 suite failed.
```

Python 3.11, secret scan, Ruff, mypy, production frontend build, bundle token hygiene and the listed backend/frontend/robotics Python suites passed. The two robotics browser suites could not connect to their port-5173 page; the full pipeline exits 1. No overall-green claim or robotics phase advancement. An earlier full run retained an unrelated robotics-bridge stress timeout; its isolated rerun and the subsequent complete 574-test backend run passed.

```text
scripts\build_android.ps1 -WifiHost 192.168.31.31 -WifiPin 452295bec0eaff7cbd238e6adeb19cbe9279d99142c9a652122bc9b8f8fad2a9
PASS production ControlGuard: 75 real JVM checks; session expiry/generation/stop, finite actions, Unicode identity and protected apps
PASS production Android TLS/cache: real repeated TLS handshakes; factory reuse; wrong pin and wrong host rejected
LIMIT isolated loopback TLS fixture; physical Wi-Fi acceptance remains required
BUILD SUCCESSFUL in 30s
PASS signed Android APK; exact INTERNET/notifications/full-screen-call-alert permissions; SHA256=4c9ba5c27a2f49921a45fc444f239abfd7a26bc06885b848495910b21328b2a7
```

Android lint: zero errors, 27 warnings. The TLS check compiles production Java and performs real loopback TLS handshakes; it is not an Android OS or phone test. The 75 JVM policy checks do not execute the Android framework cache methods; those are exercised by the physical tests below. The build also passed 28 existing call-broker JVM checks; calls remain on hold. Focused tests separately passed 62 scope/protocol/backend cases, 44 proxy/protocol cases and 13 HUD unit tests; they overlap the complete suite.

`scripts\verify_phone_control_hud.py` passed against the compiled production HUD and real isolated backend with an explicitly simulated device: exact Back review/cancel/confirm, fresh manual Start requirement, uncertain receipt remaining unverified, replay suppression, zero browser page errors and graceful shutdown. Its first run exposed a test synchronization race; the retained final run waits for the real queued response. It performed no physical phone effect.

The actual phone voice attempt (`scripts\verify_phone_app_control.py --device-id 5b9045ae-2f32-4e5b-86e7-cc75e2dc91ee --action launch_app --app Calculator --voice`) produced:

```text
REAL local ASR Open calculator on my phone. seconds 1.108
REAL voice route permission_required device android
```

The helper failed its completion assertion, and the follow-up check printed `Refused voice task queued= False`. Back was not sent in that initial 0.5.0 attempt. Failed and subsequent uncertain runs are retained unchanged.

The real 0.5.2 acceptance used that same helper with `--action launch_app --app Calculator --voice`, followed only after completion by `--action navigate_back --voice`:

```text
PASS paired-phone receipt Verified foreground app: com.google.android.calculator seconds 5.58
PASS paired-phone receipt Back window verified: com.google.android.calculator#1432 -> app.jarvis.companion#1430 seconds 3.49
```

The user was away during the first 0.5.2 trial and explicitly requested a repeat. New task IDs were used; the existing task was not replayed. The repeat produced:

```text
PASS paired-phone receipt Verified foreground app: com.google.android.calculator seconds 3.11
PASS paired-phone receipt Back window verified: com.google.android.calculator#1434 -> app.jarvis.companion#1430 seconds 3.25
```

The user then answered `Yes, I saw Calculator open and Back return` to the question requiring observation without manual navigation. A read-only SQLite check found all four 0.5.2 tasks durably completed with `verified=True`, under one manually started session across a 95.3-second task span. That span is not a continuous network-latency measurement. At final Stop preflight the session was already off; Stop returned successfully and the four-action grant remained saved. This does not establish another active-session Stop test. Both voice trials used generated speech through real local ASR, not a new human-microphone test. Prior human microphone, YouTube/Home, active Stop and manual lock/unlock acceptance remain documented separately.

## 5. Evidence

All listed raw files are under `docs/evidence/`, captured directly from commands with `*>&1 | Tee-Object` and retained unchanged, including failures:

- Scope/native/phone: `phone-back-backend-checks.txt`, `phone-back-native-preservation.txt`, `phone-back-approved-grant.txt`, `phone-back-real-capability.txt`, `phone-back-real-open.txt`, `phone-back-start-refusal-check.txt`, `phone-back-timeout-owner-samples.txt`.
- Checks/builds: `phone-back-pipeline.txt`, `phone-back-stress-recheck.txt`, `phone-transport-pipeline.txt`, `phone-back-panel-tests.txt`, `phone-back-real-hud.txt`, `phone-back-real-hud-final.txt`, `phone-transport-focused.txt`, `phone-transport-android-build.txt`, `phone-transport-reviewed-apk.txt`, `phone-back-transport-final-lint.txt`, `phone-back-staged-security.txt`.
- Preservation/deployment: `phone-back-snapshot-complete.txt`, `phone-back-primary-source-complete.txt`, `phone-transport-snapshot.txt`, `phone-transport-primary-source.txt`, `phone-transport-reload-preflight.txt`, `phone-back-report-snapshot.txt`.

Source and online SQLite snapshots are in local AppData, including `JARVIS\backups\phone-back-primary-complete-20261029-030716` and `phone-transport-primary-20261029-033421`. Primary source changes were checked before applying and its unrelated changes/index preserved. The completed 0.5.0 APK share stopped gracefully through its owned signal. No process was forcibly terminated.

Follow-up raw evidence: `phone051-native-process.txt`, `phone051-native-transport-ready.txt`, `phone051-real-session-stability.txt`, `phone051-real-voice-calculator.txt`, `phone051-real-voice-back.txt`, `phone051-physical-postcheck.txt`, `phone051-end-of-trial-stop.txt`; `phone052-window-build.txt`, `phone052-reviewed-apk.txt`, `phone052-pipeline.txt`, `phone052-wifi-handoff.txt`, `phone052-real-voice-calculator.txt`, `phone052-real-voice-back.txt`, `phone052-repeat-preflight.txt`, `phone052-repeat-calculator.txt`, `phone052-repeat-back.txt`, `phone052-real-durable-stop.txt`, `phone052-primary-source.txt` and `phone052-primary-source-complete.txt`. The last two preserve the initial deployment guard refusal and its corrected narrow application. AppData snapshots include `phone052-window-refresh-20261029-184317` and `phone052-primary-20261029-185046`.

## 6. Not done / limitations / known issues

Real Back now has automatic receipts and manual confirmation. The original 20–30-second timeout did not recur in the 61.7-second continuously sampled 0.5.1 run or prevent either 0.5.2 trial. Uninterrupted 15-minute operation and interruption of an Android effect in flight remain unverified. No new physical-microphone Back test was run. API 30–32's root-refresh fallback was not tested on physical hardware; the actual CMF phone uses Android 16. The APK remains a development/debug build.

Back can legitimately return uncertain when Android keeps the same window ID/package, or enters a protected/unavailable window. No text capture or second Back is used to force verification. Recents, taps, scrolling, typing, screen viewing, phone microphone capture, file transfer and external messages are unavailable. SIM/call-center work remains on hold.

## 7. Security and privacy notes

Legacy grants retain exactly their previous three actions; corrupt scope data fails closed. An online SQLite backup precedes the legacy schema migration. Scope changes bind exact actions and revision to a single-use T2 broker ticket and invalidate the old session. The separately approved Back ticket `appr-a530ef5544d0` was consumed for the current pairing only; revoked and duplicate records remain unchanged.

Phone actions still require the exact grant, advertised capability, visible manual timed session, unlocked device, password/protected-window shielding and one-use task lease. Stop/disconnection do not auto-resume. Transport changes add no retry of ambiguous actions. The pooled client rejects cookies and receives authorization separately per request; TLS caching is endpoint/pin-specific and stores no credential. Existing certificate validation, pinned host, loopback backend, finite LAN routes, auth, body limits and no-redirect policy remain enforced. No new endpoint or permission was added; the auth matrix records schema changes.

Runtime data, backups, APKs and TLS fixtures stay in local AppData. No credential extraction, new service, purchase, phone call, message, dialer change, OS permission change or firewall change occurred. Installation approval for 0.5.0 does not authorize installing 0.5.1; the existing Back grant does not need approval again.

The user performed the 0.5.1 update and explicitly approved the exact 0.5.2 hash before that update was shared/installed. Neither installation changed the existing grant. Window cache invalidation uses the service's supported API, not an OS setting or permission change; no new event subscription or passive capture was added. Existing bounded receipt details now include package/window identities already used by the verifier, without screen text or lease disclosure in the product panel.

## 8. Decisions and deviations

Remove avoidable transport reconstruction and add stage-specific diagnostics rather than extending permission or replaying work. Preserve all failed/uncertain attempts, even after the successful correction. Android documents cache invalidation at https://developer.android.com/reference/android/accessibilityservice/AccessibilityService#clearCache(); fresh observations plus bounded transition waiting corrected the observed false negative on this phone. The initial deployment guard detected unrelated primary auth-matrix additions and refused before modification; a narrow checked insertion then preserved all of those additions and the primary index. No native restart was required for the Android-only 0.5.2 delta.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. The reviewed four-action slice now includes verified Back. Continue with focused usability/device-context improvements and a separately observed sustained-session run when useful. Keep the current pairing and grant; any new phone capability still needs a concrete reviewed scope expansion before enablement.
