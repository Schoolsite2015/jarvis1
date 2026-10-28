# Real Wi-Fi phone control and readable desktop receipts — 2026-10-29

## 1. Summary

JARVIS Mobile 0.4.1 executed real app discovery, a voice-routed YouTube launch, and Home on the user's CMF Phone 1 through the existing encrypted Wi-Fi gateway. Android returned verified receipts. The user independently confirmed that YouTube opened and Home appeared. No ADB runtime control was used.

The remaining startup blocker was a pairing mismatch: the earlier approved pairing had been revoked and two new chat-only records created. A harmless phone chat identified the current record, `5b9045ae-2f32-4e5b-86e7-cc75e2dc91ee`. The user explicitly approved that identity's finite app-control grant, and broker ticket `appr-4619eede11a3` was approved/consumed through the owner API. The revoked identity's approval was not transferred. The current grant survived two normal desktop relaunches.

The desktop panel now shows readable verified receipts, short pairing identities, manual refresh and unavailable/stale status. It refreshes on visibility/focus return, bounds status requests, and disables device actions when status is unavailable. The new production panel was inspected in the actual native desktop app.

## 2. Files changed

- `frontend/src/components/PhoneControlPanel.tsx`: readable results, strict receipt verification, identity labels, refresh/recovery, freshness checks and cancellation of status requests.
- `frontend/src/api/client.ts`: optional AbortSignal for the existing authenticated status request; no route or permission change.
- `frontend/src/PhoneControl.test.tsx`: seven additional cases, ten phone-panel tests total, covering focus refresh, network failure, stale status, malformed/unverified receipts and hidden internal lease data.
- This report, historical phase status notes and raw acceptance/test evidence. Android code and APK bytes were not changed in this continuation.

## 3. How to run and verify

Open the existing desktop JARVIS shortcut and keep JARVIS running. Its Wi-Fi gateway starts with the previously approved preference. On the unlocked phone, open Phone control and manually review/start the visible 15-minute session. Use desktop push-to-talk or text, for example `Open YouTube on my phone`, `List apps on my phone`, or `Go home on my phone`. Settings → Android Companion shows grants, session status and actual receipts. The generic launcher discovers apps; it is not a separate hardcoded YouTube recipe.

Opening the desktop does not start a phone session. Existing grant approval need not be repeated unless pairing identity or scope changes. Keep the existing pairing; re-pairing creates a different identity that starts chat-only.

## 4. Tests

Real physical-phone commands, executed with `.venv\Scripts\python.exe scripts\verify_phone_app_control.py --device-id 5b9045ae-2f32-4e5b-86e7-cc75e2dc91ee` and the listed options:

```text
--action list_apps --deliveries 5
REAL owner deliveries 5 duplicate receipts 4
PASS paired-phone receipt Found 66 launchable apps; showing up to 25 seconds 2.17

--action launch_app --app YouTube --voice
REAL local ASR Open YouTube on my phone. seconds 1.091
REAL voice route queued device android
REAL voice route completed device android
PASS paired-phone receipt Verified foreground app: com.google.android.youtube seconds 7.97

--action navigate_home
PASS paired-phone receipt Verified foreground app: com.nothing.launcher seconds 2.59
```

Voice acceptance used generated Windows speech through the real local ASR, authenticated WebSocket, device router, phone lease and Android execution/receipt path. It does not verify a human microphone recording in this continuation. Physical manual confirmations are the user's separate Yes responses for YouTube and Home. Five owner deliveries exercised the same discovery task ID; four were suppressed as duplicates.

`scripts\test.ps1` ran: 564 backend tests, 54 robotics Python tests, secret scan, Ruff, mypy, frontend production build and bundle token hygiene passed. Its first frontend run had one new test fail because the fake clock stopped before the next freshness check; the test now advances through that periodic check. A complete frontend rerun (`vitest run --reporter=verbose`) passed **83/83**, including all ten phone-panel tests. Two unrelated robotics browser suites still fail at their unavailable port-5173 page. No overall-green pipeline claim. Raw failed output is retained.

Both worktree and primary production builds passed. `scripts\verify_phone_control_hud.py` passed against the real compiled browser HUD and an explicitly isolated simulated device: exact grant preview/cancellation, disabled ungranted actions, and zero browser page errors. This fixture test performed no physical phone action. Actual native observation separately showed the three real completed receipts in the new panel.

Owner Stop returned 200 while the session was already off. A subsequent command returned `permission_required`, with no task queued and the saved grant preserved. This is off-session refusal evidence, not a test of interrupting an active phone action.

## 5. Evidence

Real device logs: `phone041-real-discovery.txt`, `phone041-real-voice-launch.txt`, `phone041-real-home.txt`, `phone041-durable-receipts.txt`, `phone041-stop-refusal.txt`. Pairing diagnosis/approval: `phone041-reported-off-preflight.txt`, `phone041-pairing-mismatch.txt`, `phone041-pairing-audit.txt`, `phone041-current-pairing-grant-preview.txt`, `phone041-current-pairing-approved.txt`. Native recovery/gateway: `phone041-native-recovery.txt`, `phone041-restored-gateway.txt`, `phone-panel-native-restart.txt`.

Checks/builds: `phone041-acceptance-pipeline.txt`, `phone-panel-clarity-tests.txt`, `phone-panel-clarity-final-tests.txt`, `phone-panel-clarity-build.txt`, `phone-panel-primary-build.txt`, `phone-panel-real-browser.txt`, `phone-panel-primary-source.txt`. Every raw file is direct command output, retained unchanged. The private installed-app inventory is omitted from acceptance logs; only its count is printed.

Local AppData snapshots: `JARVIS\backups\phone041-real-acceptance-20261029-021957`, `phone-panel-clarity-20261029-022109`, and `phone-panel-primary-20261029-022431`. The focused source delta was applied after validation, preserving the primary checkout's index and unrelated changes. Native closure used normal Alt+F4; no process was forcibly terminated.

## 6. Not done / limitations / known issues

The phone session went inactive after the Home test. The user has been asked whether lock/Stop caused it; its exact cause is not yet verified. Do not claim a tested uninterrupted 15-minute background session. Active notification Stop, phone-lock acceptance and a human-microphone phone command remain outstanding in this continuation. The current phone session is off.

The phone main-screen shortcut still uses a static permission-required label; the dedicated page and desktop panel provide actual state. Back, recents, scrolling, tapping, typing, screen viewing, phone microphone capture, file transfer and external messages remain unavailable in this slice. The APK is still a development build. SIM/call-center work remains on hold.

## 7. Security and privacy notes

The grant remains exactly app discovery/launch/Home for the approved pairing. Chat-only duplicate and revoked records were left unchanged; no silent permission transfer, re-pairing, credential extraction, OS permission change, new APK, dialer change or paid service occurred. Raw lease data is no longer rendered as a product receipt. The detailed app list stays collapsed by default and is requested under the approved grant.

The optional status AbortSignal changes only a read request. No new endpoint or auth exception was added. Backend permission/session enforcement remains authoritative even while the HUD is backgrounded. Stop stays available during stale/offline status and approval review. Existing protected-window/password shielding remains enforced.

The isolated compiled-HUD test logged the existing configured public weather request during app initialization, a hotkey collision with the running native instance, and a browser socket-reset message during teardown. Assertions passed and the isolated server shut down normally. No new external integration was introduced.

## 8. Decisions and deviations

Use the exact current paired identity and the confirmation broker instead of transferring a revoked identity's grant. Validate real phone effects before polishing their receipts. Preserve the same 0.4.1 phone installation and pairing while improving only the desktop panel. Refreshing the native WebView did not load the new assets, so the idle app was closed normally and relaunched through its existing installed EXE. The native API and gateway returned 200/listening afterward, with real receipts and the grant intact.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. Resolve the reported reason for the session ending, finish active Stop/lock and human push-to-talk acceptance, then add the next bounded navigation capability with concrete reviewed permission changes where needed. No repeated approval is needed for the unchanged current grant or installed 0.4.1 APK.
