# JARVIS API & WEBSOCKET SECURITY AUTH MATRIX

## Timed phone app control (operator APK)

- `GET /companion/control`: owner Bearer only, T0; grants, session liveness and recent receipts. Device credentials are refused.
- `POST /companion/control/grant`: owner Bearer only, exact single-use T2 broker approval even in Turbo. Binds paired device, current grant revision, enabled state and the exact `actions` list. Defaults remain the original three actions; optional `navigate_back` requires a new review. Existing grants never acquire Back automatically. Snapshot precedes grant mutation; a legacy database also receives an online snapshot before its scope table is added. Does not enable Android Accessibility or a phone session.
- `POST /companion/control/command`: owner Bearer only. `phone_app_action` passes the existing ToolExecutor T1/Ask-Everything/taint broker path and requires a current grant plus a live timed session. Task IDs suppress duplicate delivery; a changed session/content cannot reuse an old task ID.
- `POST /companion/control/stop`: owner Bearer only, T0 halt; cancels pending phone tasks and invalidates the local session. It never sends a Home/Back or other device action.
- `POST /companion/device/control/poll`: paired device Bearer only; desktop credentials are refused. Only this device's reviewed grant/session can receive a one-use lease. Optional `supported_actions` advertises this phone build's finite capabilities and defaults to the original three for older APKs. Capabilities are bound to the manual Start; changing them ends the session. Advertising an action grants no authority: dispatch requires both the exact owner grant and phone capability. Receipts must match device/session/task/lease and cannot report completed without verification. No grant means no control; chat pairing alone is insufficient. This exact POST path is the only added LAN gateway path; size, TLS pin, Host/Origin, redirect and credential restrictions remain in force. A revoked token cannot poll or acknowledge.

Sessions require a phone Start handshake, expire after 15 minutes, and are not restored after backend/phone restart, Stop, grant change, lock or disconnect. Leases are never redelivered after a lost HTTP reply. Expired leased actions become uncertain. Scope: installed-launcher app discovery/launch, Home and separately granted Back. Back verification observes package/window identity only; Android acceptance alone or a same-window change does not produce verified completion. Arbitrary taps, text input, URLs, files, sends, calls, purchases and settings changes are not exposed. Global Stop invalidates sessions; network Stop latency is bounded by phone polling/network timeouts, not claimed instantaneous across Wi-Fi. New inbound WebSocket types: none. `test_phone_control.py` covers the auth matrix, broker, exact scope, old-APK compatibility, lease, replay, restart and receipt boundaries; OS effects are simulated in those protocol tests.

Transport lifecycle: the LAN gateway reuses at most four upstream connections and rejects cookie storage/forwarding; each request carries only its own device Authorization header. Control forwarding has a four-second total deadline, below the phone's five-second read timeout, and never retries a lease request. Chat retains its longer bounded timeout. The phone caches one SSL factory for the exact endpoint/certificate pin, preserves certificate/address verification, and labels timeout stages without logging credentials. A stale HTTP response cannot stop or dispatch into a newer phone session. Timeout/disconnection still ends control; pooling does not grant automatic reconnection or replay authority.

Window verification (Android 0.5.2): active-window reads invalidate the service cache on API 33+ and refresh the root. An unavailable transition root can be observed again within the existing Back deadline; protected/password windows still fail closed. The existing bounded receipt detail may contain the before/after package and window IDs already used for verification. No screen text, new route, schema field, permission or action scope is added. Same-window/unavailable outcomes stay uncertain without retrying Back.

Conversation device routing: existing authenticated text/voice entry points recognize a phone as the direct object of an English/Hinglish/Hindi system-control request, not only an "on my phone" suffix. Unsupported power/lock/system-setting intents return an Android unsupported task result before any PC executor, phone action or language-model generation. Quoted content and informational questions do not gain device authority. Natural Home follow-ups use the existing expiring per-connection context. No power-control tool, new route, inbound message type or phone grant is added.

Android UI operator (0.6.0): `POST /companion/control/task` is owner-token-only with the existing strict loopback Host/Origin checks. It requires an exact broker-approved UI grant and phone-started screen session. The existing device-only `/companion/device/control/poll` accepts bounded accessibility receipts (64 KiB gateway body cap only for this route); other gateway request limits stay unchanged. UI fields are schema-validated. Old three/four-action grants gain nothing automatically. Observations are session-memory-only and are not persisted in task/audit history. Every element action binds a fresh snapshot and observed safe action; Android rechecks focus, package, password/sensitive shielding and screen identity before acting. Unknown and T3/T4 effects remain blocked, not unlocked by the UI grant. The scoped UI session authorizes repeated ordinary navigation/search operations as requested by the user; it does not change global taint/approval rules for other tools. Screen data never enters the user-only planner as instructions. Stop invalidates the session and observations; no automatic resume or ambiguous action replay. Settings toggles, messaging, purchases, downloads and deletion are outside this UI scope.

## Controlled receptionist lab

`GET /receptionist/status`, `GET /receptionist/settings`, `POST /receptionist/settings`, `GET /receptionist/brief`, `POST /receptionist/brief`, `POST /receptionist/brief/parse`, `POST /receptionist/availability`, `POST /receptionist/lab`, `POST /receptionist/stop`, and `POST /receptionist/devices/grant` require the desktop bearer token and strict loopback Host/Origin. Availability and phone scope grants require exact T2 broker approval; caller speech has only the isolated 3-tool receptionist subset (`take_message`, `check_availability`, `request_callback`) with zero file/PC/vault/memory/browser/phone authority. Call Brief updates apply immediately without blocking on approval. Provider API keys submitted via `POST /receptionist/settings` are stored encrypted with CurrentUser Windows DPAPI outside Git/OneDrive and never returned in plaintext (`Cache-Control: no-store`). Lab creation additionally requires explicit transcription/summary consent. Stop is immediate T0 cancellation of controlled sessions.

`GET /companion/device/receptionist` and `POST /companion/device/receptionist/availability` require a revocable device credential with a separately desktop-approved receptionist scope. Mobile availability confirmation is bound to that same device, tool and argument hash. Phone credentials cannot use desktop approvals or other APIs. Live transcripts are removed from mobile status. These routes are not exposed by the Wi-Fi gateway in this desktop-only milestone.

`WS /receptionist/audio/{identifier}` requires a 60-second single-use caller ticket issued by authenticated consented lab creation; `jarvis-call` plus the ticket are the two WebSocket subprotocols. Query credentials, wrong Hosts/Origins, replay, and kill-switch-active connections are rejected. Client messages are bounded 640-byte 16 kHz PCM frames, `end`, or bounded JSON control events (`playback_ended`, `text_turn`, `end`). Server events are `connected`, `state`, `transcript`, `audio_start`, `audio_end`, `clear_audio`, `latency`, `tool_event`, `fallback`, `unclear`, `error` and 16 kHz/24 kHz PCM frames, all confined to that authenticated session. No public telephony, third-party call or SIM audio permission is implied.

## Companion private Wi-Fi gateway

`GET /companion/network` requires the desktop bearer session token and strict loopback Host/Origin. Device tokens cannot read this endpoint. It returns the public certificate fingerprint and independently probes TLS listening state.

The opt-in TLS gateway binds one specific RFC1918 IPv4 address. Its complete allowlist is `POST /companion/device/enroll` (one-use pairing code), `GET /companion/device/status` and `POST /companion/device/chat` (revocable device credential). The backend still authenticates every forwarded request and enforces scope, kill switch and pairing broker approval. Desktop credentials are rejected. No receptionist, tools, approvals, files, health, OpenAPI or WebSocket endpoint is exposed. Origins, alternate Hosts, queries, encoded paths, redirects, oversized bodies and unexpected methods fail closed. Only Authorization and JSON content type cross into loopback. Gateway access logs are disabled; authenticated backend actions retain audit logging. The phone verifies the reviewed certificate SHA-256, validity and exact IP SAN before credentials cross TLS.

*Auto-generated programmatically from FastAPI route definitions and WebSocket handlers.*
*Spec: JARVIS Phase 9.5 Hardening (Section A1 & Group E)*

## 1. REST API Endpoints

Companion routes (covered by automated authentication tests):

- `GET /companion/devices`: desktop session token; lists device metadata only.
- `POST /companion/pairings`: desktop session token; exact T2 broker approval issues a one-use code (120 seconds, five failed guesses).
- `POST /companion/revoke`: desktop session token; exact T2 broker approval, revokes device and cancels its active chat.
- `POST /companion/device/enroll`: expiring pairing code as Bearer credential; approved chat-only grant; single-use exchange. JSON required.
- `GET /companion/device/status`: revocable device Bearer credential, T0; desktop session token rejected on device-only routes.
- `POST /companion/device/chat`: revocable device Bearer credential, JSON, T0 chat/system-clock only, no tool execution; kill switch enforced.

Device credentials cannot authorize any other route or WebSocket. Backend stays on loopback; Android pilot requires an authorized ADB reverse tunnel. No public or LAN listener is added.

| HTTP Method | Endpoint Path | Auth Required | Content-Type Requirement | Permission Tier | Confirmation Requirement |
|---|---|---|---|---|---|
| `POST` | `/agent/execute` | **YES (Bearer Token)** | `application/json` | `T1 - T3 (Dynamic per Tool/Agent Tier)` | Always Required (Broker / Confirmation Modal) |
| `GET` | `/agent/executions` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/agent/executions/{execution_id}` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/agent/executions/{execution_id}/cancel` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/agent/executions/{execution_id}/pause` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/agent/executions/{execution_id}/resume` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/agent/executions/{execution_id}/retry` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/agent/plan` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/agent/scenarios/run` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/agent/subagents` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/allowlist` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/allowlist/app` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `DELETE` | `/allowlist/app/{name}` | **YES (Bearer Token)** | `N/A` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `DELETE` | `/allowlist/domain` | **YES (Bearer Token)** | `N/A` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/allowlist/domain` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `DELETE` | `/allowlist/folder` | **YES (Bearer Token)** | `N/A` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/allowlist/folder` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/approvals/pending` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/approvals/{approval_id}/decision` | **YES (Bearer Token)** | `application/json` | `T2 (Security Broker Action)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/audit/logs` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/brain/benchmark` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/brain/benchmark/latest` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/brain/models` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/brain/router/config` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/brain/router/config` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/briefing/evening` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/briefing/generate` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/briefing/morning` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/computer-use/browser/navigate` | **YES (Bearer Token)** | `application/json` | `T3 (External Side-Effect)` | Always Required (Broker / Confirmation Modal) |
| `POST` | `/computer-use/emergency-stop` | **YES (Bearer Token)** | `application/json` | `T4 (Destructive / High Impact)` | Always Required (Broker / Confirmation Modal) |
| `POST` | `/computer-use/execute` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/computer-use/scenarios/run` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/computer-use/screenshot` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/computer-use/status` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/computer-use/windows` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/conversations` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/conversations` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/conversations/search` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/conversations/{conversation_id}/export-encrypted` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/conversations/{conversation_id}/messages` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/conversations/{conversation_id}/summarize` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/conversations/{conversation_id}/title` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/health` | **NO (Public Probe)** | `N/A` | `T0 (Public Read-Only)` | None |
| `POST` | `/knowledge/index` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/knowledge/pause` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/knowledge/resume` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/knowledge/search` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/knowledge/status` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/memories` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/memories` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/memories/forget-all` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/memories/search` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `DELETE` | `/memories/{memory_id}` | **YES (Bearer Token)** | `N/A` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/monitors/check` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/monitors/create` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/monitors/list` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/operator/artifacts` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/operator/command` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/operator/contacts` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/operator/contacts` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `DELETE` | `/operator/contacts/{contact_id}` | **YES (Bearer Token)** | `N/A` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/operator/follow-up/done` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/operator/grants` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/operator/grants` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/operator/grants/{grant_id}/revoke` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/operator/whatsapp/limits` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/operator/workflows` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/receptionist/availability` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required |
| `GET` | `/receptionist/brief` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode |
| `POST` | `/receptionist/brief` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Immediate non-blocking receptionist brief |
| `POST` | `/receptionist/brief/parse` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Immediate non-blocking brief parser |
| `POST` | `/receptionist/devices/grant` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required |
| `POST` | `/receptionist/lab` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Requires explicit caller consent |
| `GET` | `/receptionist/settings` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Masked status only; `no-store` |
| `POST` | `/receptionist/settings` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | DPAPI secret write; no plaintext readback |
| `GET` | `/receptionist/status` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode |
| `POST` | `/receptionist/stop` | **YES (Bearer Token)** | `application/json` | `T0 (Emergency Halt)` | Immediate session stop |
| `POST` | `/research/deep` | **YES (Bearer Token)** | `application/json` | `T3 (External Outbound Web)` | Always Required (Broker / Confirmation Modal) |
| `POST` | `/research/fetch` | **YES (Bearer Token)** | `application/json` | `T3 (External Outbound Web)` | Always Required (Broker / Confirmation Modal) |
| `POST` | `/research/search` | **YES (Bearer Token)** | `application/json` | `T3 (External Outbound Web)` | Always Required (Broker / Confirmation Modal) |
| `POST` | `/research/summarize` | **YES (Bearer Token)** | `application/json` | `T3 (External Outbound Web)` | Always Required (Broker / Confirmation Modal) |
| `POST` | `/research/youtube` | **YES (Bearer Token)** | `application/json` | `T3 (External Outbound Web)` | Always Required (Broker / Confirmation Modal) |
| `GET` | `/robotics/models` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/robotics/models/{model_name}/inspect` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/robotics/simulation/frame` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/robotics/simulation/reset` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/robotics/simulation/state` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/robotics/simulation/step` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/robotics/simulation/perturb` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/robotics/status` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/robotics/viewer/close` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/robotics/viewer/launch` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/scheduler/jobs` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/scheduler/jobs` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `DELETE` | `/scheduler/jobs/{job_id}` | **YES (Bearer Token)** | `N/A` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/scheduler/jobs/{job_id}` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/scheduler/jobs/{job_id}/acknowledge` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/scheduler/jobs/{job_id}/pause` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/scheduler/jobs/{job_id}/resume` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `POST` | `/scheduler/jobs/{job_id}/snooze` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/scheduler/proactive/suggestions` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/scheduler/proactive/sweep` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/settings/weather` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/settings/weather` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/snapshots/list` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/snapshots/restore` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/status` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/student/assignments` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/student/assignments` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `DELETE` | `/student/assignments/{asgn_id}` | **YES (Bearer Token)** | `N/A` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `PATCH` | `/student/assignments/{asgn_id}` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/student/calendar/export.ics` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/student/calendar/import.ics` | **YES (Bearer Token)** | `application/json` | `T2 (State Modification)` | Preview / Confirmation Required (unless trusted scope) |
| `GET` | `/student/due-this-week` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/student/study/start` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/student/study/stop` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/student/study/today` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/system/backup` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/tasks` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/tasks` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `DELETE` | `/tasks/{task_id}` | **YES (Bearer Token)** | `N/A` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `PATCH` | `/tasks/{task_id}` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/tasks/{task_id}/toggle` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/tools/capabilities` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/tools/execute` | **YES (Bearer Token)** | `application/json` | `T1 - T3 (Dynamic per Tool/Agent Tier)` | Always Required (Broker / Confirmation Modal) |
| `GET` | `/tools/list` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/voice/devices` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/voice/stt/config` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/voice/stt/config` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/voice/stt/transcribe` | **YES (Bearer Token)** | `multipart/form-data` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/voice/tts/synthesize` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/voice/voices` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/voice/wake-word/benchmark` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `GET` | `/voice/wake-word/status` | **YES (Bearer Token)** | `N/A` | `T0 (Internal Read-Only)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |
| `POST` | `/voice/wake-word/toggle` | **YES (Bearer Token)** | `application/json` | `T1 (Local Safe Action)` | Auto-Allowed in Balanced mode; Prompt in Ask-Everything |

## 2. WebSocket Protocols & Messages

| Transport / Type | Protocol / Direction | Auth Requirement | Permission Tier | Safeguards & Enforcement |
|---|---|---|---|---|
| `/ws` Connection Handshake | Client -> Server | **YES** (Subprotocol `jarvis-auth.<token>` or first msg `auth`) | T0 | Closed with code 1008 if unauthenticated |
| `ping` / `pong` | Bidirectional | Required | T0 | Heartbeat telemetry & connection liveness |
| `chat_input` | Client -> Server | Required | T1 - T3 | Model inference; prompt injection sanitization; broker check |
| `approval_decision` | Client -> Server | Required | T2 | Validates broker ticket ID; grants scoped execution |
| `kill_switch_toggle` | Client -> Server | Required | T4 | Emergency abort; closes network, terminates in-flight tools |
| `model_benchmark` | Client -> Server | Required | T1 | Real token generation benchmark on local hardware |
| `select_model` | Client -> Server | Required | T1 | Validates and atomically saves the fast-chat choice to local SQLite before acknowledging |
| `model_selected` / `error` | Server -> authenticated client | Required | T0 | Selection acknowledgement includes `persisted=true` only after a committed save; failed saves retain the previous selection |
| `autonomy_update` | Client -> Server | Required | T2 | Modifies runtime security posture (Ask-Everything / Balanced / Turbo) |
| `voice_toggle` | Client -> Server | Required | T1 | Synthesizer mute / unmute state |
| `robotics_stream_start` | Client -> Server | Required | T0 | Requests 10-30 Hz lightweight qpos & telemetry WebSocket stream |
| `robotics_stream_stop` | Client -> Server | Required | T0 | Stops active robotics WebSocket stream to release CPU |

## Personal Center (memory milestone 2)

Form review milestone 4 adds authenticated `POST /forms/inspect`, `POST /forms/sources`, `GET /forms/reviews`, and `GET /forms/reviews/{review_id}` (including optional source rechecks): T0, with existing Host/Origin and JSON enforcement. Inspection reads one isolated-browser form or parses bounded pasted markup, ignores existing input values, refuses credential/payment controls, and never renders or runs supplied HTML. `POST /forms/reviews` enters the T2 `save_form_review` tool, always requiring an exact single-use ConfirmationBroker ticket even under Turbo/scoped grants; task receipts deduplicate approved deliveries. It creates only an immutable local review sheet after checking schema and source hashes/quotes. No form fill, attachment, upload, external submission, or new inbound WebSocket operation exists. `test_form_reviews.py` checks authentication/documentation, value privacy, exact approval, source staleness, constraints, expiry, and no-browser-start behavior.

Form review milestone 5 adds authenticated `POST /forms/reviews/{review_id}/revise`: T0, through the untrusted-output `revise_form_review` tool. It loads only that saved historical schema into a bounded, expiring in-memory inspection, rechecks saved sources, and excludes stale mappings. It does not navigate or inspect a live browser. The existing exact T2 `POST /forms/reviews` approval path creates a linked new sheet, previews added/changed/removed values and sources, rechecks the parent snapshot and sources before saving, and never updates the original. Existing authenticated list/detail reads include bounded lineage links. `test_form_revisions.py` covers authentication, denial, replay, parent/source changes, untrusted output, restart, stop, wipe and migration preservation. No browser write, export, attachment or submission is added.

Form handoff milestone 6 adds authenticated `POST /forms/handoffs/prepare`, `GET /forms/handoffs`, `GET /forms/handoffs/{handoff_id}` (optional live sandbox recheck), and immediate `POST /forms/handoffs/stop`: T0. `POST /forms/handoffs/apply` enters exact T2 `apply_form_handoff` approval; preview binds the precise local target URL, review/plan hashes and selected values. API command receipts and a durable operation claim protect every execution entry point against replay. Preparation never navigates or writes. Execution fetches one query-free literal `http://127.0.0.1` target on port 1024–65535, without cookies/proxies/redirects, capped at 256 KiB UTF-8 HTML, then fills a separate script-disabled, service-worker-blocked context with all browser network/submission denied. Original browser tab and private controls are untouched. Selected sandbox values are snapshotted before writes and independently read back after each write. Plans expire in five minutes; failure/stop discards the sandbox; uncertain claimed operations never auto-replay. No remote handoff, credentials, live-tab fill, upload or submit route exists. `test_form_handoffs.py` checks authentication, exact tickets, staleness, snapshots, field verification, browser isolation, stop, replay and history. Full-data wipe includes handoffs and command receipts.

`POST /personal/documents/search` requires Bearer authentication and JSON enforcement (T0). It searches only approved selected-document text, returns at most five bounded excerpts with locations and hashes, and excludes archived, changed and unavailable sources. Queries are redacted in tool audits. `index_library_document` enters the existing authenticated `POST /personal/actions` route and the T2 ConfirmationBroker, binding the catalog ID and exact SHA-256. It stores ordinary local text only after approval, checks the file again before commit, and retains previous index/metadata revisions. No new WebSocket type is added. `test_document_ingestion.py` enforces authentication, approval, hashing, parser limits, source verification and taint behavior.

All Personal Center routes inherit Bearer session, Host, Origin and JSON enforcement. `GET /personal/center` reads at most 100 memories and 100 explicitly cataloged document references (T0). `POST /personal/documents/inspect` hashes one explicitly selected, canonical allowlisted local file (T0); no folder scan, text extraction or upload occurs. `GET /personal/documents/{document_id}/verify` checks that exact stored file hash (T0).

`POST /personal/actions` accepts only the registered personal tools. `remember_memory`, `update_memory`, `restore_memory`, `register_library_document` and `restore_library_document` use T2 broker/scoped authorization. `archive_memory` and `archive_library_document` always require exact T4 tickets, retain pre-change snapshots and preserve original document files. A task ID and single-use approval bind duplicate deliveries to the same outcome. The existing `POST /memories` and `DELETE /memories/{memory_id}` now enter this same broker path. Mutations no longer silently authorize themselves. Tool audit parameters redact memory contents and document paths. `test_personal_center.py` checks authentication, documentation coverage, exact approvals and refusal/retention boundaries.

## Native desktop transport (2026-10-26)

`POST /companion/network/startup` requires the desktop Bearer credential and JSON (T2). Every change requires an exact, single-use ConfirmationBroker approval binding the enabled flag, existing private IP/port, certificate fingerprint/expiry and previous startup preference, including under Turbo. Stale identity/preferences, replay, kill switch, device credentials and gateway access are rejected. It snapshots and atomically saves only the app-level startup preference; no new identity, Windows startup setting, firewall change, live listener change or phone scope is created. `test_companion_gateway.py` and the companion HUD tests cover the route, approval and preserved identity.

`GET /operator/apps` requires the existing Bearer session authentication middleware (T0). Optional `query` and `refresh` read Windows application registrations and refresh JARVIS's local inventory; they grant no launch permissions. `/operator/command`, `user_message`, and `operator_command` accept a stable `task_id` for durable duplicate suppression. Workflow approval resumption consumes the exact broker ticket once. No new inbound WebSocket types were added. Authentication, duplicate delivery, and app inventory integration are tested in `test_operator_reliability.py`.

Device routing uses these same owner-authenticated entry points, including `voice_audio_complete`; it introduces no new route, inbound message type, device scope or LAN gateway path. `voice_transcript` and `operator_command_result` include a stable `task_id`; routing results include `device` (`pc`, `android`, `all`, or null) and an honest status. Phone requests are refused before desktop tools/local commands/model fallback; current companion credentials remain chat-only. Device context expires after five minutes, is bounded to 128 contexts, and is isolated per WebSocket connection (the direct owner API has its own context). Exact owner Stop commands activate the existing global halt and cancel operator, chat/companion tasks and speech. Quoted content cannot select a device or trigger Stop. Tests: `test_device_routing.py`; real authenticated voice/HUD evidence: `device-routing-real-voice-recheck.txt`.

`POST /snapshots/restore` uses the authenticated ToolExecutor and T2 `restore_file_snapshot` broker flow, including a HUD approval card. It no longer invokes restoration directly. Restoration validates the backup hash and canonical scope, takes a snapshot of current content, and verifies the restored hash. File-creation undo requires a non-bypassable T4 recycle ticket; neither a trust grant nor Turbo bypasses deletion confirmation.

The native host adds a separate loopback-only server for compiled UI assets. `GET /_launch/<capability>` authenticates with a random 256-bit per-launch capability and sets an HttpOnly, SameSite=Strict cookie before redirecting. All `GET` and `HEAD` requests for `/index.html`, `/`, and `/assets/*` require that capability cookie and the exact loopback Host. Missing/invalid capability returns 401; Host/path traversal violations return 403. No source, runtime data, or API session credential is served by this asset server. `backend/tests/test_desktop.py::test_native_asset_routes_require_capability_and_strict_host` enforces these cases.

The read-only native `get_bootstrap` bridge returns the API credential only to the exact local dashboard document. It rejects external origins and other paths. The credential is injected at runtime and never bundled. Desktop show-window IPC is loopback-only, accepts only `show`, and verifies the existing session credential with constant-time comparison.

No new REST routes or inbound WebSocket message types were added for the desktop milestone. Conversation restoration is a field on the existing authenticated `connection_ack`. `schedule_reminder` (T1), `get_desktop_settings` (T0), and `configure_desktop_startup` (T4) use the existing authenticated tool executor. Startup always requires an exact, single-use ConfirmationBroker ticket, including in Turbo and with `confirmed=true`. The startup tool saves a pre-change snapshot and verifies the resulting HKCU Run value. Sign-in startup was not enabled during development.


### Private Vault M7 — direct desktop HUD only

- `GET /vault/status`: desktop bearer required; T0 status, no private catalog or value.
- `POST /vault/unlock`: desktop bearer required; exact single-use T2 broker approval, timed HUD capability issued only in direct response.
- `POST /vault/lock`: desktop bearer required; HUD capability + client binding required; private no-store response; no model plaintext access.
- `GET /vault/items`: desktop bearer required; HUD capability + client binding required; private no-store response; no model plaintext access.
- `POST /vault/stage`: desktop bearer required; HUD capability + client binding required; private no-store response; no model plaintext access.
- `POST /vault/commit`: desktop bearer required; HUD capability + client binding required; exact single-use T2 approval, no Turbo/trust bypass. No tool/receipt plaintext.
- `POST /vault/reveal`: desktop bearer required; HUD capability + client binding required; exact single-use T2 approval, no Turbo/trust bypass. No tool/receipt plaintext.
- `POST /vault/display-reset`: desktop bearer; exact single-use T4 approval bound to display state and every opaque client target. Only abandoned displays, no live lease. Snapshot retained; vault entries preserved. Never bypassed by Turbo/trust.


### Private Vault M8 — immutable encrypted versions

- `POST /vault/versions`: desktop bearer + timed HUD capability/client; at most 20 authenticated version metadata records for one entry. No values or historical labels are returned.
- `POST /vault/versions/stage`: desktop bearer + timed HUD capability/client; explicit manual correction encrypted in RAM, bound to the current version; no persistent write before exact commit approval. Input-free errors.
- `POST /vault/versions/commit`: desktop bearer + timed HUD capability/client + exact single-use T2 approval bound to the encrypted draft/lease; transactional compare-and-swap, encrypted preimage and immutable append. No Turbo/trust bypass.
- `POST /vault/versions/restore`: desktop bearer + timed HUD capability/client + exact single-use T2 approval bound to current and historical version IDs/hashes; appends a fresh encrypted version, never reveals/deletes/overwrites historical values. No Turbo/trust bypass.


### Private Vault M9 — reversible archive and manual review

- `GET /vault/archived`: desktop bearer + timed HUD capability/client. Archived current labels/kinds and lifecycle metadata only; no values or content history.
- `POST /vault/lifecycle`: desktop bearer + timed HUD capability/client + exact single-use broker approval bound to action, head ID/hash, lifecycle hash, lease and review date. Archive always T4; restore and review-date changes T2. No Turbo/trust bypass. Atomic snapshots, format upgrade and independent readback. No automatic deletion.

Existing reveal, correction and historical restore approvals also bind the current lifecycle hash. Archived roots are rejected by every value/history/correction entry point; archival invalidates all drafts for that root.


## Private vault sandbox handoff — milestone 10

| Method + route | Authentication | Approval and privacy |
| --- | --- | --- |
| POST /vault/handoff/prepare | Desktop bearer + current timed vault capability + client + lease | Fixed field/source metadata only; current active matching noncredential kinds; no value decryption, write or delivery. |
| POST /vault/handoff/deliver | Desktop bearer + current timed vault capability + client + lease | Exact single-use T2 broker ticket binds opaque plan/hash, client and lease; plan binds source versions, lifecycle states and fixed HUD fields. Snapshot and durable claim precede plaintext delivery. No replay/cache. No-store; no tool/model endpoint. |
| GET /vault/handoff/receipts | Desktop bearer + current timed vault capability + client + active lease | Verifies authenticated AEAD receipts and blank-snapshot metadata from `private_handoffs` without creating or migrating tables, decrypting secret values, or claiming live DOM verification. No-store; no tool/model endpoint. |


## Private live website forms

All routes below are POST under the existing `/vault` private channel. They require desktop bearer authentication, strict Host/Origin/JSON checks, no-store responses, and the owning HUD client. Private values and filenames are never broker/audit/model payloads.

- POST /vault/live/documents/stage: current timed vault capability; explicit selected bytes, bounded encrypted RAM draft only.
- POST /vault/live/documents/commit: current capability and lease; exact single-use T2 encrypted save to the existing vault.
- POST /vault/live/documents/list: current capability; decrypted document names/opaque IDs to private HUD only.
- POST /vault/live/documents/extract: current capability; bounded local parser/OCR, no ordinary indexing or model input.
- POST /vault/live/open: current capability and lease; exact T2 task authorization for the real HTTPS URL/origin; independent durable browser-display claim.
- POST /vault/live/inspect: current capability plus owning session access; live metadata to private HUD only.
- POST /vault/live/map: current capability plus owning session access; decrypts vault profile/doc metadata in memory to compute field-level mappings and validation (sensitive IDs masked).
- POST /vault/live/validate: current capability plus owning session access; validates planned field mappings, formats, cross-page consistency and duplicate-submission status.
- POST /vault/live/pause: current capability plus owning session access; pauses automated live-form actions while keeping browser shielded.
- POST /vault/live/resume: current capability plus owning session access; resumes paused live-form workflow.
- POST /vault/live/state: current capability plus owning session access; returns live form dashboard progress counters and workflow step.
- POST /vault/live/prepare: current capability plus owning session access; encrypted mappings bound to actual DOM/version, files, URL, action and lease; enforces guardian review gate on consequential submissions.
- POST /vault/live/execute: current capability/lease plus owning session access; exact single-use T3 for each complete data/action batch, including uploads and declarations. Final submission is a separate bound action. Private previews are returned directly to the HUD and omitted from the generic broker. Durable encrypted snapshot/claim precedes browser writes; replay refused.
- POST /vault/live/close: desktop bearer, owning client and separate session access; allowed after key expiry to close the owned browser. Capture stays shielded until closure is confirmed. Emergency stop and backend shutdown close this owned browser.

## Personal Vault profile intake & document lifecycle

- `POST /vault/renew`: desktop bearer + current timed vault capability/client + exact single-use T2 approval; extends active HUD lease by 120s without closing live sessions.
- `GET /vault/profile/schema`: desktop bearer required; T0 metadata-only intake schema for the five organized sections (no private values).
- `GET /vault/profile`: desktop bearer + active timed vault capability/client; returns non-sensitive fields and masked sensitive identifiers only; no-store.
- `POST /vault/profile/stage`: desktop bearer + active timed vault capability/client; encrypts staged profile intake draft in RAM; rejects health persistence and invalid IDs.
- `POST /vault/profile/commit`: desktop bearer + active timed vault capability/client + exact single-use T2 approval; atomically writes encrypted fields and encrypted audit metadata in `vault.db`.
- `POST /vault/profile/reveal`: desktop bearer + active timed vault capability/client + exact single-use T2 approval; reveals one sensitive profile field in the HUD for 10s.
- `POST /vault/profile/delete`: desktop bearer + active timed vault capability/client + exact single-use T4 approval; securely deletes one field under `PRAGMA secure_delete=ON` with encrypted audit tombstone.
- `GET /vault/profile/audit`: desktop bearer + active timed vault capability/client; returns metadata-only encrypted profile audit events.
- `POST /vault/documents/metadata`: desktop bearer + active timed vault capability/client + exact single-use T2 approval; updates encrypted document classification and verification metadata.
- `POST /vault/documents/delete`: desktop bearer + active timed vault capability/client + exact single-use T4 approval; securely deletes one stored private document and its metadata.

Existing authenticated `user_message` and `voice_audio_complete` messages enter the same local form-command dispatcher before model or general device routing. `live_form_workflow` tool results go only to the requesting socket and contain an opaque request ID, validated public URL and task state. URL follow-up is scoped to that socket; unrelated explicit PC/Android commands and global stop remain available. No new inbound message type or route was added. Private extracted/mapped values never enter chat, speech, generic approvals or model history. The command opens one secure task beside chat and prepares existing vault/opening consents; it does not bypass T2/T3 tickets. Cancel closes that task’s owned browser through the existing authenticated close route.
