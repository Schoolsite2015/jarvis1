# Device operator A — voice intake and target isolation

## 1. Summary

The first device-aware slice reuses local Whisper, native Windows app discovery/allowlists, the existing operator/confirmation broker, secure chat pairing and task receipts. Owner voice/text can select PC explicitly; a phone command never falls through to PC tools. SIM/call-center development is on hold under the new directive. No new dependency or paid service was introduced.

Delivery status: source merged into the primary checkout with pre-change snapshots and its index preserved; primary production build passed and 64 focused routing/operator/WebSocket/auth tests passed. After the user's continuation, the idle native app closed normally through Alt+F4. Automatic approval review then blocked launching its existing installed EXE (`blocked by policy`, no more specific reason). The user was asked to launch the shortcut manually; no new window/listener was visible at the subsequent read-only checks. Final native verification remains outstanding. The verified source changes are saved as a focused milestone; no all-native-delivered claim is made.

## 2. Files changed

- `backend/operator/device_routing.py`: shared English/Hinglish/Hindi target markers, short-lived connection context, contradictory-target clarification and exact Stop intent.
- `backend/operator/engine.py`, `backend/api/websocket.py`: guard every existing operator entry point, preserve task identity through speech, acknowledge duplicate turns and share global Stop.
- `frontend/src/{App.tsx,index.css,types/hud.ts,hooks/useJarvisWebSocket.ts,components/ChatPanel.tsx}`: inline device/task receipt in the existing conversation, graphite and amber.
- `backend/tests/test_device_routing.py`, `frontend/src/DeviceRouting.test.tsx`: isolation, quoted contents, context bounds/expiry, replay, Stop, unsupported navigation and task display.
- `scripts/verify_device_voice.py`: opt-in real local speech/HTTP/WebSocket/Windows/HUD acceptance; AppData runtime and graceful server shutdown.
- `docs/API_AUTH_MATRIX.md`, this report and raw evidence.

## 3. How to run and verify

Use the desktop microphone (tap to start, tap again to send; existing 60-second cap) or type `Open Chrome on my PC`. Existing approved apps execute through the same desktop broker and independently verified recipes. `Open YouTube on my phone` reports that phone control is not enabled; `Stop everything` activates the global halt. Reset the halt with the existing visible control before more commands.

Developer acceptance, from the repository with its existing Python environment and compiled frontend:

```powershell
$env:PYTHONPATH=(Get-Location).Path
.venv\Scripts\python.exe scripts\verify_device_voice.py *>&1 | Tee-Object -FilePath docs\evidence\device-routing-real-voice-recheck.txt
```

This opens/reuses Chrome only. It does not close user windows, send messages, change permissions or install software. Its isolated service cannot register the already-owned native hotkey (Win32 1409); it shuts down gracefully and leaves the running desktop app's hotkey untouched.

## 4. Tests

Focused backend: `pytest -q -c backend/pyproject.toml backend/tests/test_device_routing.py backend/tests/test_operator_reliability.py backend/tests/test_websocket.py`. These use mocked OS/ASR effects; they are not physical-device evidence. The frontend hook/component tests inject real protocol payloads into a mocked WebSocket. TypeScript/build and full `scripts/test.ps1` output are saved separately.

Actual results so far: final focused backend **50 passed**; primary checkout focused routing/operator/WebSocket/auth **64 passed**; full-run backend **541 passed** and frontend **73 passed**. One unsupported-navigation check was added after the full backend collection and is included in the 50/64 focused results. The mandatory full pipeline completed with failures in robotics, including `test_single_short_command_replies_immediately`. No all-green full-pipeline claim is made and no robotics code was changed. Both worktree and merged-primary frontend builds passed.

Real integration uses Windows SAPI-generated speech through local Whisper, actual authenticated loopback WebSockets/HTTP, real application discovery/launch verification and the production browser HUD. It is explicitly **not** a human microphone recording or an Android control test.

## 5. Evidence

`device-routing-real-voice-recheck.txt` records the actual transcript `Open Chrome on my PC.`, a completed `open_app` workflow, task ID continuity, Chrome window observation, cross-entry duplicate suppression, phone permission refusal, HUD Stop and graceful shutdown. The run saved its WAV and HUD screenshot under `%LOCALAPPDATA%\JARVIS\test-runs\device-voice-2c3c624cadc54194be6c5a444290bb8a`.

Actual raw output excerpts:

```text
PASS cross-entry duplicate suppressed completed
PASS production HUD: PC completion, phone permission boundary, text emergency stop; zero browser errors
PASS isolated service stopped gracefully; running native JARVIS was not restarted
```

`device-routing-focused-final.txt`, `device-routing-build-recheck.txt`, and `device-routing-pipeline.txt` retain command output. Initial failed build/UI runs are retained too; the initial UI test used a stale compiled bundle, and TypeScript exposed two errors subsequently fixed. No failed evidence was edited into a pass.

## 6. Not done / limitations / known issues

This is a bounded first slice, not completion of all universal-operator milestones. Android control/voice, Accessibility enablement, MediaProjection, notification access, SAF/file transfer and generic observed-screen commands remain unimplemented here. PC conversation commands for back/home/scroll report unsupported before model fallback; existing supported desktop workflows remain available. Hindi/Hinglish target parsing is tested, but recognition accuracy for Hindi/Hinglish has not been established; the cached base CPU recognizer has known limitations. No wake-word reliability or physical microphone action claim is made. Recent context resets on reconnect and expires after five minutes; multi-device workflows ask for clarification rather than guessing. Existing broader robotics failures remain outside this phase's authorization.

## 7. Security and privacy notes

Backend remains loopback-only; gateway and phone grants are unchanged. No device/root credential appears in output or the compiled bundle. Runtime test data/audio/screenshots stay outside OneDrive. Target names are not per-app command handlers and discovery does not grant launch. T2+ and tainted-turn broker enforcement stays in the existing engine. Exact Stop cannot be triggered by quoted text. No external communication, APK installation, dialer/forwarding change or permission enablement was performed.

## 8. Decisions and deviations

Keep the functioning Windows executor, voice and secure companion transport; add a small shared selector and inline result strip. Reject unsupported phone/screen actions honestly before the language-model path. Reuse existing receipts so a retry cannot spawn more app windows. The native desktop update must preserve the primary checkout's unrelated form/robotics/security work and back up the live databases before restart.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development is already approved. Continue with observed Windows interaction and a scoped Android Accessibility control channel. Any new APK installation needs a concrete hash/permission review and separate explicit approval; Android permissions must be enabled by the user through system UI. Keep Google Phone, forwarding off, ₹0 budget and SIM work on hold.
