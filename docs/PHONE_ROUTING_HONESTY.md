# Phone command routing and honest unsupported results

## 1. Summary

The real desktop history contained `turn of my phone` followed by the false claim `Phone powered down.` Phone power control is not implemented. Direct phone power/lock/system requests now return a deterministic Android `unsupported` result before PC execution, phone dispatch or language-model generation. The common `of`/`off` typo is covered. Natural `go to home` and `Go to home.` follow-ups now use the existing expiring phone context instead of falling through to PC/chat.

The preceding Android 0.5.2 milestone is committed as `edcc3d3`: the user confirmed seeing Calculator open and Back return without manual navigation. This desktop correction requires no APK update or additional phone grant. It is deployed to the primary source checkout and loaded by a normal native-app restart.

## 2. Files changed

- `backend/operator/device_routing.py`: direct-object system intent, polite prefixes, natural Home and terminal punctuation.
- `backend/phone_control.py`: explicit unavailable result for those unsupported phone intents.
- `backend/tests/test_device_routing.py`: English/Hinglish/Hindi cases, exact typo, phone-context Home, quoted/informational/PC app-name cases, and text/voice dispatch isolation.
- `frontend/src/DeviceRouting.test.tsx`: existing task panel renders unsupported without claiming completion.
- `scripts/verify_phone_routing_hud.py`: real compiled browser UI against an isolated authenticated backend.
- `docs/API_AUTH_MATRIX.md`, this report and direct command evidence under `docs/evidence/phone-routing-*`.

## 3. How to run and verify

Open the existing JARVIS desktop shortcut. Type `turn of my phone` or `Turn off my phone.` The result must say phone power/lock/system controls are unavailable and no phone or PC action executed. This does not turn off a device. Within the same conversation, `Go to home.` selects the phone; when its manual session is off it must ask for a visible session rather than execute elsewhere.

For supported physical operation, manually start the existing visible 15-minute session in JARVIS Mobile, leave the phone unlocked, and use `Open Calculator on my phone`, `Go back on my phone` or `Go home on my phone`. The current four-action grant is preserved. Start is never automated by this correction.

Repeatable checks from this checkout:

```powershell
& .venv\Scripts\python.exe -m pytest -c backend\pyproject.toml backend\tests\test_device_routing.py backend\tests\test_phone_control.py -q
& .venv\Scripts\python.exe -m scripts.verify_phone_routing_hud
& scripts\test.ps1
```

The HUD check requires the existing built `frontend/dist` and installed Playwright environment. It creates isolated local-AppData data/secrets, serves loopback assets/API, and closes its servers normally. It does not enroll, grant or control a real phone.

## 4. Tests

Focused backend unit/mocked integration output:

```text
61 passed, 1 warning in 11.18s
```

This includes negative text/voice dispatch checks that fail if the PC executor, PC local-command handler, phone action handler or language-model stream is called. Mocked voice tests are not microphone tests. Focused frontend unit tests passed 16 cases across the routing and phone-control panels. Ruff, including the new acceptance helper, printed `All checks passed!`.

The final `scripts\test.ps1` run against the exact-phrase revision reported `593 passed, 1 warning in 208.47s (0:03:28)` for backend pytest, `Tests  87 passed (87)` for frontend Vitest, and `Ran 54 tests in 18.156s` followed by `OK` for robotics Python. Python 3.11, secret scanning, Ruff, mypy (186 source files), the production frontend build and bundle token hygiene also passed. The two robotics browser suites failed with `Page.goto: net::ERR_CONNECTION_REFUSED at http://127.0.0.1:5173/?view=robotics_studio`. The complete script exits 1; no overall-green claim is made.

Real running-native-backend acceptance used authenticated WebSocket `user_message` and `voice_audio_complete` messages with unique task IDs; owner REST reads compared the phone queue and grant before/after. Actual output:

```text
PASS REAL text 'turn of my phone' -> android unsupported Phone power, lock and system-setting controls are unavailable in this build. No phone or PC action was executed.
PASS REAL text 'Go to home.' -> android permission_required Start a visible control session in JARVIS Mobile first
REAL local ASR: turn off my phone seconds 1.239
PASS REAL generated-speech 'Turn off my phone.' -> android unsupported Phone power, lock and system-setting controls are unavailable in this build. No phone or PC action was executed.
PASS exact typo and punctuated Home follow-up; no queued phone task; grant unchanged; phone remains off
```

Voice used real Windows TTS and local ASR, not a new human microphone recording. Home was deliberately refused with the session off, not physically executed in this milestone.

Real compiled UI acceptance command `python -m scripts.verify_phone_routing_hud` printed:

```text
PASS compiled HUD + real isolated authenticated backend: exact typo shows PHONE / unsupported / no action; chat states unavailable; zero page errors
PASS isolated servers stopped normally
```

Its screenshot was inspected visually. This is a real browser/backend integration test with isolated storage, not a physical-phone or native WebView input test. The normal desktop was separately observed open, connected and idle. Native UI input testing was abandoned when the helper could not reliably resolve geometry/focus; no input was sent to a different application.

## 5. Evidence

Raw outputs were saved directly with `*>&1 | Tee-Object` and never edited. Relevant files include `phone-routing-before-fix.txt` (13 failing new checks), `phone-routing-typo-before.txt` (both exact phrases incorrectly routed to PC), `phone-routing-focused-final.txt`, `phone-routing-hud.txt`, `phone-routing-exact-live.txt`, `phone-routing-compiled-hud.txt`, and `phone-routing-final-lint.txt`.

Preservation/reload evidence: `phone-routing-honesty-snapshot.txt`, `phone-routing-primary-source.txt`, `phone-routing-reload-preflight.txt`, `phone-routing-normal-close.txt`, `phone-routing-native-relaunch.txt`, `phone-routing-exact-primary.txt`, and `phone-routing-exact-close-ready.txt`. Source snapshots are in local AppData under `JARVIS/backups/phone-routing-honesty-20261029-192240`, `phone-routing-primary-20261029-224248`, and `phone-routing-exact-phrases-20261030-065952`.

Failed/intermediate attempts remain: `phone-routing-pipeline.txt` stopped during the build after 590 backend passes; `phone-routing-pipeline-final.txt` completed the earlier 590-backend/87-frontend revision with the known two unavailable robotics browser checks. The final exact-phrase revision uses `phone-routing-release-pipeline.txt`. The first live probe correctly rejected both requests but its postcheck referenced the wrong response field (`allowed_actions`); `phone-routing-real-text-voice-final.txt` corrects it to `actions`. The immediate normal-close probe saw the listener before graceful shutdown finished; the subsequent ready probe verified it closed. A final byte comparison found only CRLF/LF differences from the narrow Git patch deployment; `phone-routing-deployed-text-final.txt` verifies identical source after newline normalization, with no additional overwrite. Failed probes were retained rather than treated as success.

Compiled HUD screenshot: `%LOCALAPPDATA%/JARVIS/test-runs/routing-hud-3d8f446946564c11a916191bfec35f39/unsupported-phone-control.png`. No screenshot, secret or runtime database is added to Git or OneDrive.

## 6. Not done / limitations / known issues

This finite intent correction is not universal natural-language understanding. Unsupported requests outside the covered routing patterns may still reach ordinary chat; this milestone does not prove every possible phrase safe from a false model claim. It adds no phone power, lock, settings, scrolling, typing, messaging or calling capability. Calls remain on hold. Existing Back can still be uncertain for same-window/protected/unavailable outcomes. An uninterrupted 15-minute session and a physical-microphone Back trial remain unverified.

The isolated browser run logged the expected already-owned global hotkey conflict and an asyncio connection-reset callback during teardown; it exited 0, passed UI assertions and closed both servers. Its standard dashboard also requested the existing Open-Meteo weather service; no new integration was added. The two robotics browser acceptance suites require an unavailable port-5173 page, so the full pipeline is not reported as green and no robotics phase is advanced.

## 7. Security and privacy notes

No new HTTP route, inbound WebSocket type, model tool, phone permission, app installation, grant or service is introduced. The existing authenticated text/voice entry points and task-result UI carry the refusal. The exact four-action grant (`list_apps`, `launch_app`, `navigate_home`, `navigate_back`) remains attached to the current pairing; other pairing records are not changed. Phone session startup remains manual and visible. No power command, OS setting change or shell execution occurs.

The source deployment checked pre-change contents, saved AppData snapshots and preserved unrelated primary changes and index state. Native reload used normal window close and the existing launcher; no forced process termination. Runtime credentials were used only for local authentication and were not printed. Failed attempts and uncertain results remain visible in evidence.

## 8. Decisions and deviations

Route supported device intents before invoking the language model. Unsupported system requests receive a factual response rather than an attempted simulation. The exact typo and punctuated Home variant were added after inspection of real desktop history and a failing local routing probe. Existing PC dispatch remains in place. Quoted text and tested informational/app-name cases do not become phone authority.

The full regression is repeated after the final phrase changes because the earlier run had already collected the previous test revision. UI validation uses the compiled application in an isolated browser when native input geometry is unreliable. This preserves meaningful coverage without claiming native input success.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. Next, prioritize broader honest capability responses and device-context usability within the existing grant. Keep calls on hold and preserve the current pairing. Any new phone action or APK remains subject to its own concrete scope or installation review; no repeat approval is needed for these unchanged four actions.
