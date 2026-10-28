# Scoped phone Back and Wi-Fi transport hardening — 2026-10-29

## 1. Summary

Back is implemented across the finite phone protocol, Android service, voice/text route and desktop HUD. Existing grants retain discovery/open/Home; Back requires an exact broker-approved scope expansion and a phone session advertising that capability. The user approved Back for pairing `5b9045ae-2f32-4e5b-86e7-cc75e2dc91ee`, and the owner API saved it. The user reported installing approved 0.5.0, and the real phone advertised all four capabilities.

Physical Back acceptance is **pending**. Before a voice-routed Calculator launch could dispatch, the phone session went off; the route refused it and no task was queued. The user reported `Control stopped - timeout` about 20–30 seconds after Start. This differs from the service's 15-minute expiry message. Thirty-five local owner-status checks had a 16 ms median and 31 ms maximum; these do not measure the phone Wi-Fi path or establish the timeout cause.

Candidate 0.5.1 caches the endpoint/pin-specific TLS factory, adds timeout-stage reporting and rejects stale session responses. The gateway now pools bounded upstream connections and gives control forwarding a four-second deadline without automatic retries. At this checkpoint 0.5.1 installation approval is pending; desktop source is applied but its normal native restart is pending window restoration. No claim that the physical timeout is fixed.

## 2. Files changed

- `backend/phone_control.py`, `backend/api/phone_control.py`, phone tool schema/tests: exact action scopes, legacy-grant migration/backup, session capabilities and enforcement.
- `backend/companion_gateway.py` and tests: lifespan-bound connection pool, rejected cookies, per-request authorization, bounded control forwarding and redacted failure categories.
- Android service/guard/API, new `TransportIdentityCache.java`, activity text, strings and version: single Back effect with independent window-change verification, cached pinned transport, generation checks and useful timeout messages. Permissions are unchanged.
- Frontend API/panel/tests: explicit add/remove Back review, exact allowed-action display, capability-aware buttons and readable verified receipts.
- Android build/check scripts, physical acceptance helper, compiled-HUD acceptance helper, auth matrix, this report, historical acceptance update and raw evidence.

## 3. How to run and verify

Use the existing JARVIS shortcut and pairing. The approved current scope is `list_apps`, `launch_app`, `navigate_home`, `navigate_back`; it needs no repeat approval. After approval of this different APK, update in place, manually Start on the unlocked phone, and leave it unlocked. Observe an idle session beyond the reported failure interval before testing `Open Calculator on my phone`, followed by `Go back on my phone` only after a verified launch. A changed package/window can verify Back; a same-window result remains uncertain and is never retried automatically.

The prepared APK is `%LOCALAPPDATA%\JARVIS\releases\android\jarvis-mobile-0.5.1-c3e1c0454217.apk`, SHA-256 `c3e1c0454217f2cb2e49f23278f8a97d8b7865be3a38b60fc364718a0557ee4a`, 118786 bytes, version code 8. It has the same signing certificate and Wi-Fi pin as the installed app. No installation has been performed for this candidate.

## 4. Tests

Commands used, with representative actual output retained in the raw files:

```text
scripts\test.ps1
574 passed, 1 warning in 151.09s
Test Files  17 passed (17)
Tests  86 passed (86)
Ran 54 tests in 17.258s
[FAIL] Robotics real path mesh accuracy suite failed.
[FAIL] Robotics Cluster R3.1 Viewer v2 suite failed.
```

Python 3.11, secret scan, Ruff, mypy, production frontend build, bundle token hygiene and the listed backend/frontend/robotics Python suites passed. The two robotics browser suites could not connect to their port-5173 page; the full pipeline exits 1. No overall-green claim or robotics phase advancement. An earlier full run retained an unrelated robotics-bridge stress timeout; its isolated rerun and the subsequent complete 574-test backend run passed.

```text
scripts\build_android.ps1 -WifiHost 192.168.31.31 -WifiPin 452295bec0eaff7cbd238e6adeb19cbe9279d99142c9a652122bc9b8f8fad2a9
PASS production ControlGuard: 75 real JVM checks; session expiry/generation/stop, finite actions, Unicode identity and protected apps
PASS production Android TLS/cache: real repeated TLS handshakes; factory reuse; wrong pin and wrong host rejected
LIMIT isolated loopback TLS fixture; physical Wi-Fi acceptance remains required
BUILD SUCCESSFUL in 36s
PASS signed Android APK; exact INTERNET/notifications/full-screen-call-alert permissions; SHA256=c3e1c0454217f2cb2e49f23278f8a97d8b7865be3a38b60fc364718a0557ee4a
```

Android lint: zero errors, 27 warnings. The TLS check compiles production Java and performs real loopback TLS handshakes; it is not an Android OS or phone test. The build also passed 28 existing call-broker JVM checks; calls remain on hold. Focused tests separately passed 62 scope/protocol/backend cases, 44 proxy/protocol cases and 13 HUD unit tests; they overlap the complete suite.

`scripts\verify_phone_control_hud.py` passed against the compiled production HUD and real isolated backend with an explicitly simulated device: exact Back review/cancel/confirm, fresh manual Start requirement, uncertain receipt remaining unverified, replay suppression, zero browser page errors and graceful shutdown. Its first run exposed a test synchronization race; the retained final run waits for the real queued response. It performed no physical phone effect.

The actual phone voice attempt (`scripts\verify_phone_app_control.py --device-id 5b9045ae-2f32-4e5b-86e7-cc75e2dc91ee --action launch_app --app Calculator --voice`) produced:

```text
REAL local ASR Open calculator on my phone. seconds 1.108
REAL voice route permission_required device android
```

The helper failed its completion assertion, and the follow-up check printed `Refused voice task queued= False`. Back was not sent. This was generated speech through real local ASR, not a new human-microphone acceptance test. Prior human microphone, YouTube/Home, Stop and manual lock/unlock acceptance remain documented separately.

## 5. Evidence

All listed raw files are under `docs/evidence/`, captured directly from commands with `*>&1 | Tee-Object` and retained unchanged, including failures:

- Scope/native/phone: `phone-back-backend-checks.txt`, `phone-back-native-preservation.txt`, `phone-back-approved-grant.txt`, `phone-back-real-capability.txt`, `phone-back-real-open.txt`, `phone-back-start-refusal-check.txt`, `phone-back-timeout-owner-samples.txt`.
- Checks/builds: `phone-back-pipeline.txt`, `phone-back-stress-recheck.txt`, `phone-transport-pipeline.txt`, `phone-back-panel-tests.txt`, `phone-back-real-hud.txt`, `phone-back-real-hud-final.txt`, `phone-transport-focused.txt`, `phone-transport-android-build.txt`, `phone-transport-reviewed-apk.txt`, `phone-back-transport-final-lint.txt`, `phone-back-staged-security.txt`.
- Preservation/deployment: `phone-back-snapshot-complete.txt`, `phone-back-primary-source-complete.txt`, `phone-transport-snapshot.txt`, `phone-transport-primary-source.txt`, `phone-transport-reload-preflight.txt`, `phone-back-report-snapshot.txt`.

Source and online SQLite snapshots are in local AppData, including `JARVIS\backups\phone-back-primary-complete-20261029-030716` and `phone-transport-primary-20261029-033421`. Primary source changes were checked before applying and its unrelated changes/index preserved. The completed 0.5.0 APK share stopped gracefully through its owned signal. No process was forcibly terminated.

## 6. Not done / limitations / known issues

Real Back, the 0.5.1 physical timeout outcome, uninterrupted 15-minute operation and interruption of an Android effect in flight remain unverified. The native app was minimized and the Windows helper could not recover observation after detecting user input; manual window restoration is pending before normal restart. The transport pool is therefore not yet claimed live in that native process. The prepared APK remains a development/debug build.

Back can legitimately return uncertain when Android keeps the same window ID/package, or enters a protected/unavailable window. No text capture or second Back is used to force verification. Recents, taps, scrolling, typing, screen viewing, phone microphone capture, file transfer and external messages are unavailable. SIM/call-center work remains on hold.

## 7. Security and privacy notes

Legacy grants retain exactly their previous three actions; corrupt scope data fails closed. An online SQLite backup precedes the legacy schema migration. Scope changes bind exact actions and revision to a single-use T2 broker ticket and invalidate the old session. The separately approved Back ticket `appr-a530ef5544d0` was consumed for the current pairing only; revoked and duplicate records remain unchanged.

Phone actions still require the exact grant, advertised capability, visible manual timed session, unlocked device, password/protected-window shielding and one-use task lease. Stop/disconnection do not auto-resume. Transport changes add no retry of ambiguous actions. The pooled client rejects cookies and receives authorization separately per request; TLS caching is endpoint/pin-specific and stores no credential. Existing certificate validation, pinned host, loopback backend, finite LAN routes, auth, body limits and no-redirect policy remain enforced. No new endpoint or permission was added; the auth matrix records schema changes.

Runtime data, backups, APKs and TLS fixtures stay in local AppData. No credential extraction, new service, purchase, phone call, message, dialer change, OS permission change or firewall change occurred. Installation approval for 0.5.0 does not authorize installing 0.5.1; the existing Back grant does not need approval again.

## 8. Decisions and deviations

Treat the timeout as an unresolved transport failure rather than extending session permission or silently replaying work. Remove avoidable transport reconstruction and add stage-specific diagnostics, then test on the actual phone. Do not label a socket timeout as the 15-minute session expiry. Preserve the failed physical attempt and test failures. The primary checkout contains the reviewed source delta; normal native restart and the different APK's explicit installation approval remain separate prerequisites for complete physical acceptance.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. Await the pending 0.5.1 installation approval and manual desktop window restoration, load the transport change, update in place, then verify idle survival, launch and Back with real receipts and the user's physical observation. If timeout persists, use the new stage/duration and gateway failure log to locate it. Keep the current four-action grant and pairing unchanged.
