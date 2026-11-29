# Phase 1 — Frontend UI & Architecture Audit

## 1. Architecture, Bundler & Entry Points

- **Stack (`frontend/package.json`):** React `18.3.1`, React DOM `18.3.1`, Vite `6.2.0`, Tailwind CSS `3.4.19`, Lucide React `1.16.0`, `react-markdown` `10.1.0`, `three` `0.186.1` (3D robotics viewport only), Vitest `3.0.6`, ESLint `9.21.0`, TypeScript `5.7.3`.
- **Entry Point (`frontend/src/main.tsx` -> `desktop.ts` -> `App.tsx`):**
  - `initializeDesktop()` handles `?desktop=1` (`window.pywebview.api.get_bootstrap()`) before mounting `App`.
  - CSP in `frontend/index.html` allows `self` scripts/fonts (`font-src 'self' data:`), loopback WebSocket/HTTP, and `unsafe-inline` styles — fully compatible with offline bundled `@fontsource` fonts and CSS variables.
- **State & Real-Time Transport:**
  - `frontend/src/hooks/useJarvisWebSocket.ts`: Single WebSocket `/ws` (`jarvis-token`) handling `connection_ack`, `chat_input`, streaming tokens, `approval_requested`/`approval_resolved`/`approval_decision`, `kill_switch_toggle`, `model_benchmark`, `select_model`, `autonomy_update`, `voice_audio_complete`, `voice_toggle`, `barge_in`, `get_metrics`, `robotics_stream_start`/`stop`, `jarvis-live-form-request` custom event.
  - `frontend/src/api/client.ts`: Bearer-authenticated REST client (`sessionStorage` token in non-desktop/test mode, in-memory `desktopApiUrl` + token under PyWebView). No `localStorage` UI preferences exist yet (`jarvis-theme`, `jarvis-accent`, `jarvis-sidebar-collapsed` will use `localStorage` cleanly in Phase 2–3).
  - `frontend/src/calls/audio.ts`: `CallAudioClient` opens a 16 kHz `AudioContext`, `AudioWorkletNode` (`/receptionist-audio.js`), and `/receptionist/audio/{id}` WebSocket. It emits discrete `onState(...)` transitions (`connected`, `idle`, `listening`, `thinking`, `speaking`, `interrupted`, `ended`, error text) and **does not** expose `AnalyserNode` frequency bins. Per contract §7, Call Center's Voice Stage will be strictly **state-driven** without modifying call logic and without fake waveform simulation.

## 2. Routes, Pages & Sub-Pages Inventory

Primary navigation sections in `App.tsx` (`HudSection`):
1. `home` — Hero + System summary, Chat stream & composer (`ChatPanel`), collapsible `TodaySidebar`, inline `HomeApprovalCard`, `ActiveRunCard`, side-docked `FormCommandTask` when form command active.
2. `calls` — `CallCenterPanel`: Availability card, Controlled voice session + consent + language, Live conversation, Phone access grants, Platform limits, Call summaries.
3. `forms` — Dedicated Form Filling Workspace (`App.tsx`): `Live Form Filling` (`VaultPanel workflow` -> `LiveFormAssistant`) and `Personal Vault Intake` (`VaultPanel initialTab="intake"` -> `VaultIntakePanel`).
4. `tasks` — Segmented tabs: `Reminders & Scheduler` (`RemindersSchedulerPanel`), `Student Life` (`StudentDashboardPanel`), `Briefings` (`BriefingPanel`).
5. `activity` — Segmented tabs: `Approvals Queue` (`ApprovalQueuePanel`), `Audit Ledger` (`AuditViewerPanel`), `Agent Loop` (`AgentExecutionPanel`), `Computer Use` (`ComputerUsePanel`), `Operator Workflows` (`DesktopOperatorPanel`).
6. `memory` — Segmented tabs: `Memory Center` (`PersonalCenterPanel`), `Private Vault` (`VaultPanel` + `VaultSandboxPanel` + `VaultHistoryPanel` + `VaultRetentionControls` + `VaultIntakePanel`), `Form Review` (`FormReviewPanel` + `FormHandoffPanel`), `Memories` (`MemoryManagerPanel`), `Knowledge Base` (`KnowledgeBasePanel`), `Snapshots` (`SnapshotsPanel`).
7. `research` — `ResearchPanel` (`Research Queries` & `Page Monitors`).
8. `robotics` — `TrainingStudioPanel` (lazy-loaded) + `G1ThreeViewport` (also rendered standalone via `?view=robotics_studio`).
9. `settings` — `SettingsView` + `PhoneControlPanel` + `CompanionPanel` + `AllowlistEditorPanel` + `OperatorSettingsPanel` + `ApplicationsPanel` + `SystemHealthPanel` + `BenchmarkResults` + `DesktopPreferencesPanel`.

Global chrome & overlays:
- Top bar (`App.tsx` header + `KillSwitch`)
- Left sidebar (`NavigationSidebar`)
- Disconnected modal (`SetupConnectionCard`)
- Toast stack (`NotificationCenter`)
- Embedded sub-modals/dialogs (`VaultPanel`, `VaultIntakePanel`, `LiveFormAssistant`, `CallCenterPanel`, `PhoneControlPanel`, `MemoryManagerPanel`, `RemindersSchedulerPanel`, `StudentDashboardPanel`, `AllowlistEditorPanel`).

## 3. Potentially Dead / Unreferenced Components

Static search across non-test `frontend/src/` showed 5 component files with 0 runtime references:
- `frontend/src/components/AuditPanel.tsx` (replaced by `AuditViewerPanel.tsx`)
- `frontend/src/components/CoreOrb.tsx` (inline hero orb / canvas supersedes or unused)
- `frontend/src/components/SettingsDrawer.tsx` (replaced by `SettingsView.tsx`)
- `frontend/src/components/StatusStrip.tsx` (replaced by header pills / `WorkspaceOverview.tsx`)
- `frontend/src/components/TasksPanel.tsx` (replaced by `RemindersSchedulerPanel.tsx`)

*(Will verify against all `.test.` imports before removing in Phase 8.)*

## 4. Functionality Checklist (Control → Handler → API/Socket)

- **Global Topbar & Shell:**
  - Connection status indicator ← WS `connectionStatus`
  - Model pill (`qwen3:0.6b` etc.) ← `activeModel`, `installedModels` (click opens Settings > AI models)
  - Ollama pill (`Ollama: Online [CPU-Only]` / offline) ← `isOllamaOnline`
  - Mic status ← `isRecording`, `voiceStackStatus.is_muted`
  - Mute toggle → `setMuted(!isMuted)` → WS `voice_toggle`
  - Settings button → `setActiveSection("settings")`
  - Kill switch (`Ctrl+Shift+K`) → `toggleKillSwitch` → WS `kill_switch_toggle`
- **Home:** Chat submit (`sendUserMessage` -> WS `chat_input`), Stop (`stopGeneration` -> WS `stop_generation`), Mic record/finish (`startRecording`/`stopRecording` -> `/voice/stt/transcribe` or WS `voice_audio_complete`), Approval A/D (`decideApproval` -> WS `approval_decision`), Pause/Resume/Cancel agent (`api.pauseAgent`/`resumeAgent`/`cancelAgent`), Briefing generate (`api.generateBriefing`), Today sidebar collapse.
- **Call Center:** Refresh (`api.receptionistStatus` + `companionDevices`), Review availability (`api.receptionistAvailability` -> `companionDecision`), Grant device (`api.receptionistGrant` -> `companionDecision`), Start test call (`CallAudioClient.start` -> `api.receptionistLab` + `/receptionist/audio/{id}`), Stop (`CallAudioClient.stop` + `api.receptionistStop`).
- **Tasks:** Scheduler CRUD/pause/resume/acknowledge/snooze + proactive sweep (`/scheduler/jobs*`, `/scheduler/proactive/sweep`), Student assignments CRUD + Pomodoro timer (`/student/assignments*`, `/student/study/start|stop`) + ICS import (`/student/calendar/import.ics`), Morning/Evening briefings (`/briefing/morning|evening|generate`).
- **Activity:** Approvals queue (`/approvals/{id}/decision`, `A`/`D` hotkeys), Audit logs filter, Agent execute/pause/resume/cancel/retry (`/agent/*`), Computer use screenshot & emergency stop (`/computer-use/*`), Operator command & app inventory (`/operator/*`).
- **Memory & Files / Form Filling:** Personal Center (`GET /personal/center`, `POST /personal/actions`, `POST /personal/documents/inspect|search`), Private Vault (`/vault/{status,unlock,lock,renew,items,archived,stage,commit,versions*,lifecycle,reveal,display-reset,handoff/*,profile/*,documents/*}`), Live Forms (`/vault/live/{open,inspect,map,validate,pause,resume,state,prepare,execute,close,documents/*}`), Form Review & Handoff (`/forms/*`), Memories (`/memories*`, `/memories/forget-all` T4 wipe), Knowledge Base (`/knowledge/*`), Snapshots (`/snapshots/list|restore`).
- **Research & Robotics:** Search/deep/summarize/YouTube (`/research/*`), Page monitors (`/monitors/*`), Robotics telemetry & viewer controls (`TrainingStudioPanel`, `?view=robotics_studio`, `G1ThreeViewport` untouched inside container frame).
- **Settings:** Model select (`WS select_model`) & benchmark (`WS model_benchmark`), Voice/STT config (`/voice/*`), Autonomy tier (`WS autonomy_update`), Allowlists (`/allowlist/*`), Desktop startup (`executeTool configure_desktop_startup`), Weather (`/settings/weather`), Backup (`/system/backup`), Companion & Phone Control (`/companion/*`), True Wipe (`/memories/forget-all`).

## 5. Legacy Styling, Purple/Blue & Control Inventory

- **Banned Purple/Blue/Indigo/Cyan Leaks Found:**
  - `RemindersSchedulerPanel.tsx`: 21 `indigo-*` classes (primary `+ New Schedule` button, header clock tile, schedule badges/inputs).
  - `StudentDashboardPanel.tsx`: 31 `purple-*` classes (inputs, badges, submit buttons).
  - `BriefingPanel.tsx`: 6 `indigo-*` / `blue-*` / `purple-*` classes (Evening toggle button, metadata accents, section icons).
  - `CoreOrb.tsx` & `AuditPanel.tsx` (unreferenced): `#00E5FF`, `#8b5cf6`, `purple-*`.
  - `tailwind.config.js` & `index.css`: legacy aliases `heroBlue`, `cyanGlow`, `purple`, `blue`, `sky`, `cyan`, `#b89a63`, `.hud-panel`, `.hud-scanlines`, body radial/grid lines.
  - `G1ThreeViewport.tsx:747`: Three.js 3D XYZ axis helper (`0x3b82f6` Z-axis standard convention inside untouched 3D canvas component — viewer logic stays untouched per §7).
- **Native `<select>` Count:** 23 `<select>` elements across 14 active components (`AuditViewerPanel` 2, `CallCenterPanel` 2, `DesktopOperatorPanel` 1, `FormReviewPanel` 1, `G1ThreeViewport` 1 [inside untouched 3D viewer toolbar], `LiveFormAssistant` 4, `MemoryManagerPanel` 2, `OperatorSettingsPanel` 1, `PersonalCenterPanel` 3, `RemindersSchedulerPanel` 2, `ResearchPanel` 1, `SettingsView` 1, `StudentDashboardPanel` 2, `VaultIntakePanel` 1, `VaultPanel` 1, `VaultSandboxPanel` 1). All `<select>` controls outside the untouched `G1ThreeViewport` component will be replaced by the shared accessible custom `Select` listbox primitive.
- **Typography & Copy Bugs Visible in Before Screenshots:**
  - ALL-CAPS nav/headings/buttons (`CALL CENTER`, `LONG-TERM NEURAL MEMORY & FTS5 RETRIEVAL STORE`, `AUTONOMOUS SCHEDULER & ROUTINES`, `TRUE WIPE (T4)`).
  - `[CTRL+SHIFT+K] KILL SWITCH` bracket text instead of icon + label + `<kbd>` keycap.
  - Misplaced `"general"` category input inside Memories search/filter row (`MemoryManagerPanel.tsx:131`).
  - Raw ISO timestamps (`created_at`) instead of `Asia/Kolkata` formatted dates with raw tooltip/copy.
  - Call Center H1 shows slogan `"A thoughtful first response."` instead of `"Call Center"`; Memories T4 wipe sits loudly in top header instead of bottom Danger zone.
  - Mixed tab styles (`Memory Center` outlined button vs plain icon buttons).
- **Keyboard Shortcuts:**
  - `Ctrl+Shift+K`: Emergency kill switch (`KillSwitch.tsx:15`)
  - `A` / `D`: Approve / Deny pending broker approval (`HomeApprovalCard.tsx`, `ApprovalQueuePanel.tsx`)
  - Note: Test suites (`App.test.tsx`, `panels.test.tsx`, `receptionist.test.tsx`, `form-*.test.tsx`, `live-form.test.tsx`, `vault-*.test.tsx`, `personal-center.test.tsx`) query several old ALL-CAPS nav strings (`"HOME"`, `"SETTINGS"`, etc.) and call `fireEvent.change` on native `<select>`. During Phases 3–8, Vitest test selectors will be updated cleanly to match the new accessible custom `Select` and sentence-case copy while keeping every functional & security assertion intact.
