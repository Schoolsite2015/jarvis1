# JARVIS Capabilities Truth Table (Phases 0–9.5)

**Hardware Baseline**: Intel Core i5-12400F (6P/12T, CPU-only inference), 16 GB DDR4 RAM, GT 610 (legacy GPU, not used for inference).  
**Security Posture**: Balanced Autonomy, ConfirmationBroker enforced, Bearer Token Auth, Network Isolated.

| Phase | Subsystem / Feature | Real Status | Implementation Evidence | Honest Limitations & Hardware Reality |
|---|---|---|---|---|
| **Phase 0** | Workspace & Environment Baseline | **Working** | Python 3.11.9 venv, Node 20+, 6 test gates in `scripts\test.ps1` | OneDrive desktop location requires migration to `C:\dev\jarvis` |
| **Phase 1** | Local LLM Brain & Ollama Integration | **Working** | `backend/brain/router.py`, `backend/tests/test_brain.py` | CPU-only inference. Large 14B+ models exceed RAM/latency threshold. Quantized 3B–8B models required. |
| **Phase 2** | Local SQLite Storage & FTS5 Knowledge | **Working** | `backend/storage/database.py`, `backend/knowledge/indexer.py` | WAL mode active. Cloud-sync folder creates locks; resolved by local storage path. |
| **Phase 3** | Security Broker & Permission Tiers | **Working** | `backend/security/broker.py`, `backend/tools/allowlist.py` | T3/T4 actions require explicit broker tickets. Tainted turns demote T1 to require approval. |
| **Phase 4** | Voice Stack (Whisper STT + TTS + Wake Word) | **Working** | `backend/voice/stt.py`, `backend/voice/dialogue.py` | Faster-Whisper tiny.en runs on CPU (~150ms TTFT). Wake-word detector runs locally with 0 network calls. |
| **Phase 5** | Built-in Local Tools & Extensibility | **Working** | `backend/tools/builtin/`, `backend/tests/test_tools.py` | System info, files, volume, processes, weather, tasks all pass with allowlist boundaries. |
| **Phase 6** | Research Pipeline & Deep Scraping | **Working** | `backend/research/fetcher.py`, `backend/research/search.py` | SSRF-hardened against RFC 1918/link-local/metadata IPs. Readability + DuckDuckGo fallback. |
| **Phase 7** | Computer Use & Desktop Automation | **Working (Partial)** | `backend/computer_use/direct_input.py`, `backend/computer_use/uia.py` | Direct UIA / PyAutoGUI works in active desktop sessions. Headless sessions return `(None, 0, 0)` honestly. |
| **Phase 8** | Agentic Loop & Multi-Step Planner | **Working** | `backend/agent/loop.py`, `backend/agent/planner.py` | Strict 10-step / 3-verification-failure circuit breaker. JSON repair pipeline handles malformed outputs. |
| **Phase 9** | Cinematic HUD Command Center | **Working** | React 18 + Vite + Tailwind, 10 tactical tabs, Playwright E2E suite | Full network isolation verified (0 external outbound requests). WCAG a11y: 0 issues. |
| **Phase 9.5** | Security Hardening & Honesty Audit | **Working** | Bearer auth on all routes, PBKDF2 600K iterations, single config file | OneDrive sync warning active; awaiting user confirmation to delete old copies and move to `C:\dev\jarvis`. |
| **Phase 10** | Autonomous Scheduler, Notifications, Briefing & Student Life | **Working** | `backend/scheduler/`, `backend/notifications/`, `backend/briefing/`, `backend/student/`, `backend/tests/test_scheduler.py`, `frontend/src/components/{RemindersSchedulerPanel,BriefingPanel,StudentDashboardPanel}.tsx` | Fixed timezone `Asia/Kolkata` baseline; Windows toast uses PowerShell WinRT; TTS voice muted when disabled; RFC 5545 ICS calendar sync (Google Calendar OAuth explicitly deferred); Proactive engine strictly read-only and notify-only. |
| **Task UI-1** | HUD Simplification & Clean 6-Section UX | **Working** | `frontend/src/App.tsx`, `frontend/src/components/{NavigationSidebar,TodaySidebar,HomeApprovalCard,ActiveRunCard,SystemHealthPanel,SettingsView}.tsx`, `scripts/run_hud_e2e_and_screenshots.py` | 6 clean sections (Home, Tasks, Activity, Memory & Files, Research, Settings). Removed fake radar, arc-reactor readouts, and simulated telemetry cards. Multi-res captures (1920x1080, 1366x768, 1024x768); 0 axe-core violations; 0 external outbound requests. |
