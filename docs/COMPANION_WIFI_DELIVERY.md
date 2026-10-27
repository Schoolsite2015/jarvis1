# Android companion: private Wi-Fi delivery

## 1. Summary

Implemented Android 0.2.0 and a private TLS gateway so paired chat no longer depends on ADB. PC: 192.168.31.31; CMF Phone 1: 192.168.31.140; router: 192.168.31.1. Real private-IP TLS, authentication, local AI, restart, revocation, Android Java TLS and production HUD tests passed. Actual phone installation/peer traffic remain unverified, pending explicit APK approval.

## 2. Files changed

`backend/companion_gateway.py`, `backend/api/companion_network.py`, desktop runtime, Android `ConnectionProfile` / `PinnedTls` / client / activity, Android Companion HUD, version/build tooling, auth matrix, regression and real verification scripts. Unfinished receptionist changes are excluded from this delivery. `backend/desktop/standard_user.py`, its real child test and `scripts/run_companion_wifi_standard.py` provide a least-privilege worker when the development terminal is elevated.

## 3. How to run and verify

```powershell
.venv\Scripts\python.exe -m backend.companion_gateway --host 192.168.31.31 --prepare
.venv\Scripts\python.exe -m backend.companion_gateway --host 192.168.31.31
.venv\Scripts\python.exe -u scripts/run_companion_wifi_standard.py --host 192.168.31.31 --verify --hud
```

The backend remains on 127.0.0.1:8000. For a normal, non-elevated terminal, type `stop` into the module helper input for graceful shutdown. On this PC use the standard worker: create a new stop-signal path under local AppData/JARVIS, then run `scripts/run_companion_wifi_standard.py --host 192.168.31.31 --stop-file PATH`; create that owned signal file to stop it. The wrapper removes administrator authority and does not request elevation. Optional `--prepare --start-with-jarvis` opts into app-level gateway lifecycle; preparation alone does not. `start_with_jarvis: false` in the local connection manifest disables this option next launch. No Windows startup/firewall setting changes.

Updated desktop Settings → Android Companion displays the independently checked TLS state and connection descriptor. This desktop-specific APK includes the public host/fingerprint; ordinary builds can accept the reviewed descriptor in Connection. Keep the existing app/data/pairing. Keep JARVIS, gateway and PC running on the same LAN. No remote/cloud tunnel is provided.

## 4. Tests

- Unit / mocked integration: final isolated staged source reported `60 passed in 6.17s` for gateway, SQLite pairing/broker, auth, desktop and real child privilege checks. Staged Mypy passed 164 source files; its production build and three companion HUD tests also passed. Companion model responses in those tests are explicitly mocked.
- Real integration: isolated AppData runtime; actual private-IP TLS; exact broker-approved single-use enrollment; system clock; live qwen2.5:3b reply (staged-release measured request 7.56s); managed desktop gateway restart preserving identity/pairing; immediate durable revocation. Production HUD showed the real listening address/fingerprint with zero page errors.
- Actual Android Java classes on JVM: trusted identity accepted, wrong pin and IP SAN rejected, invalid/public/plaintext profiles rejected. This does not substitute for running the APK on Android.
- Offline APK build/signature/lint: success; 0 lint errors, 22 warnings; INTERNET is the only permission. Old and new signing certificate SHA-256 match: `517234eed75e6dc6af942002c2528771fca7b4c2e619f91decd42fa241124250`.
- Mandated `scripts\test.ps1`: secret scan, Ruff, Mypy (170 files), 469 backend tests, TypeScript build/token hygiene, 61 frontend tests, 54 robotics Python tests passed. Overall FAILED: both existing robotics browser checks could not connect to 127.0.0.1:5173. No robotics source changed. The final pipeline includes the elevation guard and real restricted-child medium-integrity/pipe test.
- Manual phone test: pending; no updated APK installation or phone call performed.

## 5. Evidence

Raw logs: `docs/evidence/companion-wifi-*.txt`, including failures and corrected reruns, captured with `*>&1 | Tee-Object -FilePath ...`. Final real HUD verification output:

```text
PASS actual Android Java TLS/profile code: trusted identity accepted; wrong pin and wrong IP SAN rejected
PASS managed desktop gateway restart retains certificate and existing device pairing
PASS real production HUD displays independently verified TLS gateway state; zero page errors
PASS durable desktop revocation immediately blocks Wi-Fi client
NOT TESTED: actual phone APK, router peer traffic, Windows inbound firewall
```

Screenshot: `%LOCALAPPDATA%\JARVIS\development-evidence\companion-wifi.png`. APK: `%LOCALAPPDATA%\JARVIS\releases\android\jarvis-mobile-0.2.0-7896bd4ce500.apk` (44,171 bytes), SHA-256 `7896bd4ce50009846ee86359b22f8b2aef24ace93dc22356219116debd2ac5b3`. No private key or phone credential is embedded. The temporary standard-user APK download was independently checked against this hash; unknown routes were rejected. Installation was not performed.

## 6. Not done / limitations / known issues

Actual phone Wi-Fi verification awaits installation approval/action. The live helper is running separately from the existing desktop process; app-level startup is not enabled. The optional in-process desktop lifecycle requires a standard desktop process. Source integration into the concurrently modified primary checkout is separate; its existing running backend already supports this limited gateway. Router peer isolation can block traffic. PC IP changes or certificate expiry require a reviewed connection update; identity never rotates silently. Certificate lifetime: one year. Calls, Android audio, remote access and cloud providers are unavailable in this APK. Existing robotics browser failures remain open.

## 7. Security and privacy notes

The gateway binds one RFC1918 address, rejects public peer IPs and accepts only pairing enrollment, device status and chat. The backend authenticates every request and enforces kill switch, pairing broker and revocation. Desktop credentials, tools, approvals, receptionist, files, health, OpenAPI, WebSockets, browser Origins, alternate Hosts, query tokens, encoded paths and redirects are rejected. Body/reply sizes, failed auth, concurrency, body reads and shutdown are bounded; proxy environment settings and forwarded/cookie headers are ignored.

The phone checks exact reviewed SHA-256, validity, signature and literal IP SAN during TLS; normal hostname validation remains enabled. No trust-all manager. References: [Android TLS guidance](https://developer.android.com/privacy-and-security/security-ssl), [cryptography X.509 tutorial](https://cryptography.io/en/stable/x509/tutorial/). Secrets/identity/snapshots stay in local AppData. Existing Keystore credential remains intact. The terminal and Explorer session were found elevated; those listener attempts were stopped. Final integration, Java and HUD checks ran with administrator authority false. The live gateway was independently verified with Administrators disabled and medium integrity (8192). Only the current process's own token is restricted; no OS security policy or other user's token is changed. See [Microsoft restricted process guidance](https://learn.microsoft.com/en-us/windows/win32/secauthz/restricted-tokens).

Optional APK sharing serves only one selected, hash-checked public signed APK under a temporary random download capability. Plain HTTP is used only for the APK, never chat or pairing; Android update signing must match the installed app. No directory listing or credential access. Do not uninstall the existing app to work around a signature mismatch. No firewall rule, administrator permission, paid service or phone forwarding change is introduced.

## 8. Decisions and deviations

The user's cable-free connection request took priority over ongoing receptionist work. No wireless ADB, new dependency, extra Android permission, cloud tunnel or router change. Desktop identity is reviewed through the signed update or explicit phone confirmation. Existing least-privilege pairing is preserved.

## 9. Proposed next phase ("Approved to continue?")

Ordinary development remains authorized. APK installation approval is pending. After approval, deliver the signed update, verify actual CMF Wi-Fi chat without ADB, then resume controlled receptionist voice work. Do not claim the phone connected until verified.
