# Companion gateway: reviewed app startup

## 1. Summary

Added an exact-confirmation control for starting the already configured encrypted Wi-Fi gateway with JARVIS. This removes the need to launch a separate helper on subsequent app launches after the owner enables the preference. It does not enable Windows sign-in startup. The live owner's preference remains unchanged until explicitly approved.

## 2. Files changed

`backend/api/companion_network.py` adds the desktop-only T2 route. `backend/companion_gateway.py` validates the existing certificate/manifest, snapshots the previous manifest and atomically saves/verifies the preference. The companion HUD/API client, backend/frontend regressions, authentication matrix and real TLS/HUD verifier accompany it. No dependency or Android permission changed.

## 3. How to run and verify

In Windows JARVIS, open Settings → Android Companion → Review enable Wi-Fi startup. Review the exact address/certificate and confirm. The change applies at the next app launch. Disabling the preference does not stop an already running gateway. Existing pairing remains valid; use the same Wi-Fi and keep the PC/JARVIS running.

Executed:

```powershell
.venv\Scripts\python.exe -u scripts/run_companion_wifi_standard.py --host 192.168.31.31 --verify --hud
```

Actual output includes `PASS real broker-approved app startup preference: snapshot saved; identity unchanged` and `PASS real HUD startup preview/cancel/disable/enable; live Wi-Fi stays connected and certificate is preserved`.

## 4. Tests

Focused backend tests: `49 passed, 1 warning in 9.72s`. Companion HUD tests: `5 passed (5)`. Mypy: `Success: no issues found in 179 source files`. The full mandated pipeline passed 521 backend tests, 71 frontend tests, 54 robotics Python tests, lint/types and production build/token hygiene. Its two existing robotics browser checks still fail because port 5173 is absent; the overall pipeline is not passing. Real integration uses isolated AppData databases, a standard-user worker, actual private-IP TLS, real broker decisions, managed gateway restart, authenticated device status, actual Android Java pin/SAN rejection and local Ollama generation. The production HUD's cancel/disable/enable flow passed with zero page errors. The test revokes only its own isolated test pairing and gracefully closes owned helpers. No phone action or owner setting is changed by the test.

## 5. Evidence

Raw command output: `docs/evidence/companion-startup-focused-initial.txt`, `companion-startup-real.txt` and `companion-startup-pipeline.txt`, captured with `*>&1 | Tee-Object -FilePath ...`. The unedited browser test screenshot is `%LOCALAPPDATA%\JARVIS\development-evidence\companion-wifi-startup.png`; its test identity/port are isolated from the phone's live identity. Native/source deployment evidence is recorded separately when applied.

## 6. Not done / limitations / known issues

The owner must approve this saved preference before it is enabled. An already running separate helper retains ownership until gracefully stopped; this switch does not seize its listener. App startup still requires a usable configured PC address and unexpired pinned certificate. PC-off operation, public routing and calls remain unavailable. This app setting is independent of Windows sign-in startup. The existing two robotics browser pipeline checks require their separate port-5173 server.

## 7. Security and privacy notes

Desktop Bearer authentication, strict JSON and an exact single-use broker ticket bind the flag, previous preference, private IP/port and certificate fingerprint/expiry. Wrong action, pending/replayed ticket, independent settings changes, device credentials, gateway entry and emergency stop are rejected. The existing identity is checked without creating files during preview. Saving takes a local manifest snapshot, replaces the preference atomically and independently verifies the resulting identity/state. It grants no phone capability or public bind and changes no firewall, UAC or Windows startup configuration.

## 8. Decisions and deviations

Reused the existing standard-user desktop gateway lifecycle and companion confirmation flow. The user explicitly approved activation for the live address and certificate on 2026-10-27; activation and native delivery are recorded below after execution. The new control applies next launch so it cannot interrupt an active phone conversation. Production Android remains the approved chat-only 0.2.1 build. Deployment preflight detected concurrent form-revision documentation, so that file requires a clean three-way merge rather than replacement; unrelated source/index work is preserved.

## 9. Proposed next phase ("Approved to continue?")

Continuous development remains approved. Finish native delivery and, only after the exact owner approval, hand the existing helper's lifecycle to JARVIS and verify the same pinned identity. Physical microphone testing and broader receptionist capabilities remain separate from these gateway tests.
