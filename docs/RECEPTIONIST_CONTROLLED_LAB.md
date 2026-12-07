# Controlled receptionist voice lab

## 1. Summary

The CMF companion's Wi-Fi chat is manually confirmed by the user and independently corroborated by the live clock/local-model audit receipts in `companion-wifi-phone-confirmed.txt`. This milestone adds a real, consented desktop voice lab: duplex PCM, VAD interruption, Whisper recognition, local Ollama generation, English/Hindi synthesis, exact availability confirmation and persistent source-grounded summaries. It is a controlled in-app IP audio session, not a public telephone number or SIM interception.

## 2. Files changed

`backend/receptionist/` contains storage, speech interfaces and session engine. `backend/api/receptionist.py` authenticates owner controls and single-use audio tickets. The availability tool/local command path uses exact broker approval; scoped companion access is separate. `CallCenterPanel`, `calls/audio.ts` and the AudioWorklet implement the graphite/amber HUD and microphone lifecycle. Backend/frontend tests, auth matrix, optional Hindi setup and real verification scripts accompany the feature. Windows startup prepares speech libraries before the GUI owns its main thread; model weights remain lazy.

## 3. How to run and verify

```powershell
.venv\Scripts\python.exe -u scripts/verify_receptionist.py --speech-only
.venv\Scripts\python.exe -u scripts/verify_receptionist.py --hud
& scripts\test.ps1
```

The verification script lowers its worker's effective privileges, uses isolated AppData databases and known synthetic callers, and shuts down its owned backend gracefully. It does not dial, use the physical microphone, modify the running assistant's availability or send third-party communications. Production Call Center use requires checking consent, then Start controlled test call. Speak through the Windows microphone, interrupt the greeting, then use Stop receptionist. Availability changes require reviewing and confirming their exact preview. The Android 0.2.1 chat app has no Call Assistant UI or microphone permission; no updated phone APK is installed for this lab.

## 4. Tests

- **Unit / mocked integration:** auth/matrix coverage, broker exactness, expiry/invalid times, conservative source extraction, concurrent starts, ticket replay/origin rejection, barge-in, stop cleanup, closing audio before blocked storage, private availability separation, device scope/self-confirmation and unsupported-promise regressions. Mock speech/model classes exist only in tests.
- **Real integration:** actual SAPI caller WAV → timed WebSocket PCM → VAD barge-in → local Whisper base → live qwen2.5:3b → SAPI output PCM → SQLite summary. The English fixture was recognized exactly, including Rahul and the callback request. One complete measured iteration took 24.49 seconds from caller audio start through finished response playback; another guarded response took 15.66 seconds. These include 5.21 seconds of caller input and spoken output, not just model latency.
- **Real browser integration:** a known WAV supplied through Chromium's explicit fake-media test device passes through the actual AudioContext/AudioWorklet and authenticated socket. The production HUD displays availability, transcript and real persisted summary; consent gates start; Stop ends microphone tracks. This is not a manual physical-microphone test.
- **Manual:** the user confirmed phone Wi-Fi chat, not this new call lab's physical microphone or a telephone call.
- **Full mandated pipeline:** raw final output is in `docs/evidence/receptionist-pipeline.txt`: Ruff, Mypy (171 files), 492 backend tests, production build/token hygiene, 65 frontend tests and 54 robotics Python tests passed. Overall the pipeline failed only at the same two robotics browser suites that could not connect to port 5173. Existing robotics browser gates require their separate port-5173 server and remain distinct from receptionist acceptance. No robotics phase or source changes are authorized by this milestone.

## 5. Evidence

All raw logs are captured directly with `*>&1 | Tee-Object -FilePath docs\evidence\...`. `receptionist-real-call-import-fix.txt` records the complete real English loop and exact source summary. `receptionist-real-call-hud-fixed.txt` records actual browser microphone frames, ASR, HUD interaction and stopped tracks with zero page errors. `receptionist-real-call-final.txt` is the final run and includes a DOM assertion of the recognized caller text. Later runs supersede intermediate logs; initial failures are retained. The Call Center screenshot and controlled test WAV files are under `%LOCALAPPDATA%\JARVIS\development-evidence\receptionist`, outside Git/OneDrive.

The first live run exposed NumPy initialization waiting while the backend worker's main thread blocked on stdin. Main-thread library preparation measured 0.158 seconds and removed the stall. Another run exposed an unsupported callback promise from the small model. The exact reply is a regression case; guarded capability notices are marked in transcript metadata and UI rather than presented as original model text.

## 6. Not done / limitations / known issues

Hindi/Hinglish is experimental and **not accurate enough for public reception** in the measured samples. Hindi TTS produced 6.87 seconds of audio in 4.36 seconds; ASR took 3.092 seconds but misrecognized Rahul and other words despite high language-detection probability. Hinglish was misclassified as Urdu and badly transcribed. Language confidence is not transcript accuracy. No local speech/model guarantee is claimed from these samples.

Public numbers, SIP/WebRTC/provider routing, SIM audio, transfers, actual callback dispatch, Android call controls, phone summary UI, calendar integration and PC-off operation remain unavailable. No Grok/provider credential or paid account is configured. Semantic output guards reduce known unsupported promises but are not a proof of unrestricted model correctness; public calls remain disabled. Summary expiry currently removes records from view after seven days; physical purge/history deletion is not implemented. A cancelled native ASR/TTS computation may finish internally, with its output discarded; concurrent synthesis/recognition is bounded. Raw call audio/full conversation stays transient; summaries contain limited recognized source quotes and unverified identity claims.

Native integration is now verified separately in `RECEPTIONIST_NATIVE_DELIVERY.md`: the installed Windows app displays the Call Center with its live backend, runs without administrator authority and preserves existing records. The earlier isolated speech/browser checks remain distinct from that native launch check and from a manual physical-microphone test.

## 7. Security and privacy notes

The core remains loopback-only. Owner APIs require the desktop token; audio uses a consent-issued 60-second single-use ticket in WebSocket subprotocols, strict Host/Origin and no query credentials. The Wi-Fi bridge exposes chat/status only and does not expose these receptionist routes. Caller speech has no tools, owner memory, private availability note, calendar or permission authority. Only available/unavailable/unknown reaches the model. No owner availability is inferred from a running PC. T2 availability and phone grants use exact broker tickets; a phone can confirm only its own matching availability action, not arbitrary desktop actions.

Stop closes the audio stream before storage I/O. Frames are 20 ms / 16 kHz mono PCM16, one controlled session at a time, bounded utterances/duration and loss/silence timeouts. Local recognition uses already cached weights with `local_files_only=True`. AppData holds databases, snapshots and optional voice weights. The user explicitly approved the isolated Piper 1.8.0 / pathvalidate 3.3.1 setup. Piper's engine is GPL; the pratham voice is CC BY-NC-SA 4.0 and is restricted here to personal noncommercial controlled tests, not redistributed in the APK or repository.

## 8. Decisions and deviations

Preserved the installed Android app, pairing and existing desktop features. Added replaceable recognition/synthesis protocols and a controlled PCM transport before any external telephony. Android [audio-input restrictions](https://developer.android.com/media/platform/sharing-audio-input), [InCallService](https://developer.android.com/reference/android/telecom/InCallService) and [CallScreeningService](https://developer.android.com/reference/android/telecom/CallScreeningService) do not give an ordinary app the privileged cellular audio stream required for arbitrary AI SIM answering. A later legitimate provider route can use documented bidirectional media, such as [Twilio Media Streams](https://www.twilio.com/docs/voice/media-streams), after explicit account, recipient/routing and cost approval. Nothing paid is activated here. Chromium's [fake microphone mechanism](https://codereview.chromium.org/2043353002/patch/110001/120006) is used only in the clearly identified automated test.

## 9. Proposed next phase ("Approved to continue?")

Continuous ordinary development remains approved. Native integration and the reviewed app-level Wi-Fi startup control are complete. Next: Android Call Assistant summaries/availability and improved Hindi before public routing. New phone APK capabilities/permissions, paid providers, forwarding and actual external calls retain their separate approval requirements.
