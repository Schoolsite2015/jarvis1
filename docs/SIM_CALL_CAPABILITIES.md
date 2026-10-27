# Actual Jio SIM call path — CMF Phone 1

## 1. Summary

The user's highest-priority goal, a remote caller hearing and conversing with JARVIS on the existing Jio number, is **not achieved**. Physical inspection confirms Nothing A015, Android 16/API 36, B4.1-260928-1140, stock `user` build with `ro.debuggable=0`. Google Phone is the default dialer. The approved 0.3.0 APK is installed, existing Wi-Fi pairing works, and the app's own process confirms both cellular-audio permissions are denied. The user declined a temporary default-dialer test, has no Bluetooth dongle or telephony account/number, and specified a ₹0 personal-use budget. No paid route or forwarding is enabled.

## 2. Files changed

Android `SimCallActivity`, `SimCallService`, and `SimConfirmationBroker` implement an optional owner-operated normal SIM control path, real Telecom callbacks and bounded single-use confirmations. MainActivity retains paired chat and links to those controls. The manifest adds only notification/full-screen-call-alert declarations alongside INTERNET. It protects the Telecom service with BIND_INCALL_SERVICE; there is no microphone, contacts, call-log, CALL_PHONE, privileged capture permission, Accessibility service or automatic role request. Build/version tooling, a production-Java broker verifier and an own-app physical capability verifier accompany it. No desktop call dashboard, summary feature, cloud SDK, public server or new REST/WebSocket route was added.

Verified source commit: `bc721bc`. Ten Android/tool/report files were integrated into the primary checkout after complete preflight and per-file hash verification, without touching its HEAD/index, backend, runtime data or unrelated source. Prior originals and hashes are retained in local `sim-source-integration-76ad52c0fa9b4fd1a94dc6f63a4dfc41` under development-evidence.

## 3. How to run and verify

The installed application is `app.jarvis.companion`, 0.3.0/versionCode 4. Its signing certificate matches the previous app. Approved APK: `%LOCALAPPDATA%\JARVIS\releases\android\jarvis-mobile-0.3.0-1a65524f6fcb.apk`; SHA-256 `1a65524f6fcb0646e6b7eadd7d5be88d23a487ef088ed32ce2af6064caf69bdb`.

Executed on device `00121649R003165`:

```powershell
adb -s 00121649R003165 install -r C:\Users\pc\AppData\Local\JARVIS\releases\android\jarvis-mobile-0.3.0-1a65524f6fcb.apk
.venv\Scripts\python.exe -u scripts/verify_sim_phone.py --serial 00121649R003165
.venv\Scripts\python.exe -u scripts/verify_phone_companion.py --serial 00121649R003165 --check clock
```

Actual output: `Success`; `PASS actual installed app reports platform capabilities; no dialer-role assignment or runtime-permission prompt was automated`; `PASS real phone UI request and displayed result` followed by a real `system_clock` reply. The reverse-tunnel list was empty. No call, forwarding code or role-setting command was executed. The initial verifier's wording about no permission being granted was too broad: Android granted the approved manifest's full-screen-intent permission during installation. No separate runtime-permission or role grant was automated; the final verifier states that distinction.

## 4. Tests

- **Real JVM unit checks:** 28 checks run against the actual production Java broker: exact call/target/action/state, expiry, cancellation, replay, bounded pending tickets, safe phone-number/MMI validation and rejected AI answering modes. These do not prove cellular call operation.
- **Android compilation/lint:** the approved release built successfully, packaged the exact reviewed Wi-Fi host/pin and matched the installed signing certificate. Lint has zero errors; remaining warnings are retained in the local report. Gradle's `testDebugUnitTest` has no JUnit sources; it is not counted as Android runtime coverage.
- **Physical phone:** installed version/signer continuity, app UID capability facts and preserved authenticated Wi-Fi clock conversation. No dialer role, notification permission prompt, call action, microphone recording or default-app setting was automated.
- **Mandated core pipeline:** secret scan, Ruff, Mypy, frontend build/token hygiene, 71 frontend tests and 54 robotics Python tests passed. Backend run: 519 passed and two failures (robotics cancellation timeout and conversation ordering). Both exact failing tests passed on an unchanged focused rerun (`2 passed in 5.72s`); their root causes are not resolved here. The two existing robotics browser suites also fail because their port-5173 server is absent. The full pipeline is **not** passing.

## 5. Evidence

Raw command logs are `docs/evidence/sim-*.txt`, captured directly with `*>&1 | Tee-Object -FilePath ...`. Key logs: `sim-path-physical-inventory.txt`, `sim-path-physical-permissions.txt`, `sim-path-role-permissions.txt`, `sim-android-reviewed-release.txt`, `sim-phone-approved-install.txt`, `sim-phone-wifi-pairing-preserved.txt`, `sim-final-unchanged-dialer.txt`, `sim-final-security-review.txt`, `sim-core-regression-pipeline.txt` and `sim-regression-failures-recheck.txt`. Unsupported package-manager check commands are retained as initial failures, not treated as successful permission checks. The authoritative app-process permission checks are in the installed app's capability result.

The raw own-app screenshot/XML is under `%LOCALAPPDATA%\JARVIS\development-evidence\phone\sim\capabilities.*`. It is outside Git/OneDrive and does not contain a caller conversation. `sim-phone-final-capabilities-fixed.txt` is the final UTF-8 app-process inspection. An earlier verifier attempt brought the existing task forward instead of selecting its capability activity; the original failure is retained, and the corrected read-only navigation reorders the own-app activity without clearing drafts. `sim-primary-source-integrated.txt` records verified source delivery. Initial/intermediate APKs remain preserved; only the exact approved hash above was installed.

## 6. Not done / limitations / known issues

Concise capability matrix (API support is separate from physical call verification):

- **A — Detect incoming SIM calls:** supported through approved default-dialer InCallService callbacks; implemented, **not tested on a real call** because role change was declined. CallScreeningService is limited screening/caller-ID handling and is not an audio conversation service.
- **B — Answer:** official `Call.answer(STATE_AUDIO_ONLY)` through the dialer role; implemented behind a fresh exact owner confirmation, **not physically tested**.
- **C — End/decline:** official `Call.disconnect()` through the dialer role; implemented behind exact confirmation, **not physically tested**.
- **D — Read permitted state/caller:** real Telecom state/details callbacks, respecting withheld/unavailable caller presentation; implemented, **no real call observed**. No call history or contacts are collected.
- **E — Capture caller PCM:** **blocked for the ordinary JARVIS app**. Its own UID reports CAPTURE_AUDIO_OUTPUT denied. This is permission evidence plus the documented API restriction, not a claim that recording was tested.
- **F — Inject AI speech into the cellular uplink:** **unavailable through the ordinary public app route**. The app reports CALL_AUDIO_INTERCEPTION denied. Selecting speaker/earpiece through AudioManager/InCallService does not inject PCM. No speech-injection attempt was made.
- **G — Full duplex AI SIM conversation:** **not available / not tested**, because E/F have no supported implemented transport. AUTO/BUSY/manual-AI handling remains blocked, and no call is silently answered into silence.

Normal outgoing support opens the original Google Phone dialer with a reviewed numeric destination; the owner must press Call there. No outgoing call, scheduled cellular call, AI-conducted call or callback was tested or claimed. Actual normal-call control still requires the optional dialer role. The experimental optional component is not a verified replacement for Google Phone.

## 7. Security and privacy notes

Google Phone remains `com.google.android.dialer`. The user explicitly chose to keep it and focus on forwarding. No ADB permission grant, role assignment, AppOps change, root/system exploit, call forwarding, recipient communication, number purchase or subscription occurred. The new app does not request privileged cellular-audio access. The OS permission registry shows `signature|privileged|role`; the `role` flag does not mean the ordinary user-selected dialer receives these privileges. Android's system call-streaming role is system-only. The preinstalled Google Phone's capture grant does not transfer to JARVIS.

Each optional call action is bound to the exact live call ID, target, action, state and expiry. Owner confirmation is local to the phone and has no exported network action endpoint. Pause/stop clears pending confirmations; caller/state changes reject old ones. Audit parameters hash the target; an audit must be saved before dispatch. Callback-observed outcomes are distinguished from dispatched requests. No raw audio or call transcript is captured. Opening the original dialer is reported only as opening it, not as placing a call.

## 8. Decisions and deviations

The public APIs and actual device metadata agree on the control/audio distinction. Primary references: [InCallService/default dialer](https://developer.android.com/reference/android/telecom/InCallService), [Call methods](https://developer.android.com/reference/android/telecom/Call), [screening limits](https://developer.android.com/reference/android/telecom/CallScreeningService), [VOICE_DOWNLINK capture restriction](https://developer.android.com/reference/android/media/MediaRecorder.AudioSource#VOICE_DOWNLINK), [playback-capture usage limits](https://developer.android.com/reference/android/media/AudioPlaybackCaptureConfiguration), [Android 16 audio-policy permission enforcement](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/android16-release/services/core/java/com/android/server/audio/AudioService.java), and [system-only call-streaming role](https://android.googlesource.com/platform/packages/modules/Permission/+/refs/heads/android16-qpr2-release/PermissionController/res/xml/roles.xml).

**Forwarding route, not activated:** Jio documents unconditional, busy, no-answer and unreachable forwarding. Its FAQ says forwarding is free with an active plan, to eligible mobile/landline destinations excluding BSNL, the same Jio number and international numbers. A JARVIS availability flag is not the carrier's busy condition. See [Jio conditions](https://www.jio.com/help/faq/mobile/services/hd-voice/what-are-different-types-of-call-forwarding/) and [destination/fee rules](https://www.jio.com/help/faq/mobile/services/hd-voice/how-can-i-activate-call-forwarding-service/).

Inference from those documented interfaces: a compatible Indian destination can preserve the original number callers dial, then send bidirectional audio from its provider to an authenticated hosted voice gateway. The Windows core must remain loopback-only. The provider number, KYC, streaming entitlement, secure public media endpoint, AI service/hosting costs and a real test of the specific Jio destination would be required. No provider account or suitable number exists in this setup.

Current primary-source pricing/eligibility checks (2026-10-27):

- [Plivo India](https://www.plivo.com/voice/pricing/in/): ₹200/month domestic number and ₹0.38/min inbound/outbound, 30-second billing pulse; audio streaming included. AI, hosting and applicable taxes are additional/unquoted. Its [streaming guide](https://docs.plivo.com/docs/voice-agents/audio-streaming/concepts/audio-streaming-guide) requires an INR account and India-registered business KYC for Indian numbers. This is not a verified free personal route.
- [Exotel pricing](https://exotel.com/pricing/business-phone-system/): ₹9,999 Dabbler package for five months, including ₹4,999 rental and 5,000 credits. AgentStream is excluded and separately quoted. [AgentStream onboarding](https://docs.exotel.com/exotel-agentstream/overview-and-quickstart) requires account/KYC approval; [individual/proprietor KYC](https://docs.exotel.com/business-phone-system/kyc-verification-indian-accounts) still lists business/trade documentation. Its [Voicebot protocol](https://developer.exotel.com/docs/agentstream/websocket-protocol) supports bidirectional PCM/clear; unidirectional Stream is not sufficient for conversation.
- [Twilio](https://help.twilio.com/articles/22550748886043) does not offer Indian local/mobile numbers. A foreign trial number cannot simply be assumed to satisfy Jio's Indian forwarding-destination rules.

No verified ₹0 route satisfying this user's personal account, available hardware and original-Jio-number constraints was found. Paid services and hardware purchases are excluded by the user's explicit budget. A different VoIP demonstration is not substituted for the requested cellular behavior.

## 9. Proposed next phase ("Approved to continue?")

No further purchase, subscription, forwarding activation or dialer-role change is authorized or needed under the current ₹0 constraint. Keep the existing phone/Wi-Fi functionality. Real AI call answering can proceed only if a supported no-cost audio transport or eligible funded/provider resource becomes available; it remains unfinished. The user declined the optional default-dialer test, so that gate remains closed. This report does not claim SIM answering or full-duplex success.
