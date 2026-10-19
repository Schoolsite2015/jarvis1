# ADR 0008: Phase 7 Web Research with Sourced Citations, SSRF & Prompt-Injection Hardening, and Page Change Monitors

- **Status**: Accepted
- **Date**: 2026-10-20
- **Context**:
  JARVIS requires real-time information retrieval and web research capabilities to augment local models with fresh, verified public knowledge:
  1. Quick answer queries backed by live web search.
  2. In-depth multi-source deep research dossiers with structured bibliographies and numbered citations (`[1]`, `[2]`).
  3. Web page summarization and YouTube video caption/transcript processing.
  4. "Watch this page for changes" monitoring with persistent state and hash diffing.

  Per [`AGENTS.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/AGENTS.md) and [`JARVIS_MASTER_PROMPT.md`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/JARVIS_MASTER_PROMPT.md), the research subsystem must adhere strictly to core security, permission, and operating rules:
  - **Permission Tiering**:
    - **T0 (Auto-allowed)**: `web_search`, `fetch_web_page`, `summarize_page`, `youtube_transcript`, `deep_research` (read-only gathering of public information).
    - **T2 (Modifies State / Data)**: `page_monitor` (creates, modifies, or deletes persistent monitor records).
  - **Prompt-Injection Defense (§2.2 & §3.2)**: All web pages, external search snippets, and transcript texts are treated as untrusted data. Content is wrapped in `<UNTRUSTED_WEB_CONTENT id="..." source="...">` delimiters. Text is scanned for adversarial prompt-injection patterns (`ignore previous instructions`, `system prompt override`, `exfiltrate`). Instructions embedded inside fetched web text are never executed as system directives.
  - **SSRF Hardening**: All target hostnames are resolved to IP addresses and verified against non-routable, private, loopback, link-local, multicast, and cloud metadata addresses (`169.254.169.254`, `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `::1`). Requests to internal services are blocked prior to HTTP connection.
  - **Robots.txt & Respectful Fetching**: Respects `robots.txt` exclusion rules via `urllib.robotparser.RobotFileParser`.
  - **Paywall & Auth Refusal (§1.9 & §2.3)**: Never attempts to bypass logins, paywalls, CAPTCHAs, or anti-bot defenses. If a page requires authentication or returns HTTP 401/403, it is reported as `restricted` or `paywall_detected`.
  - **Reality Over Demos (§1.1 & §1.5)**: Distinguishes direct sourced facts from model inferences; citations are linked to actual URLs. Transcripts report `unavailable` when video captions do not exist.

- **Decision**:
  1. **Pluggable Search Router (`backend/research/search.py`)**:
     - `BaseSearchProvider` abstract interface.
     - `DuckDuckGoSearchProvider`: keyless public search via `duckduckgo-search`.
     - `SearXNGSearchProvider`: privacy-respecting metasearch engine integration.
     - `MonidSearchProvider`: integrates Monid tool discovery when API keys are configured, falling back gracefully to keyless providers when unconfigured.
     - `SearchRouter`: coordinates provider routing with automatic fallback on failure.
  2. **Safe Web Fetcher (`backend/research/fetcher.py`)**:
     - `WebFetcher` validates schemes (`http`, `https`), performs DNS lookups, and rejects private/loopback/cloud metadata IP addresses (SSRF defense).
     - Checks `robots.txt` disallow rules.
     - Strips scripts, styles, forms, and navigation cruft with `BeautifulSoup`, extracting clean article text up to configurable byte/character limits.
  3. **Research Pipeline & Prompt-Injection Hardening (`backend/research/pipeline.py`)**:
     - `plan_queries()`: decomposes broad user topics into 2–4 targeted search queries.
     - `quick_answer()`: synthesizes concise answers with explicit `[1]`, `[2]` citations and bibliography.
     - `deep_research()`: fetches multiple top sources concurrently, extracts key evidence, builds a markdown research dossier with numbered citations, and optionally saves reports to allowlisted directories.
     - `summarize_page()`: parses article text, produces executive takeaways, and flags injection patterns.
     - `summarize_youtube_transcript()`: extracts YouTube video IDs, pulls captions via `youtube_transcript_api`, and formats timestamped timeline highlights (`[MM:SS]`).
     - `wrap_untrusted_content()` and `detect_potential_prompt_injection()`: enforce §3.2 prompt-injection barriers.
  4. **Page Monitor Manager (`backend/research/monitors.py`)**:
     - Tracks watched URLs, check intervals, baseline SHA-256 hashes, and snippet diffs.
     - `add_monitor()`, `remove_monitor()`, `list_monitors()`, and `check_monitors()` methods.
  5. **Database Migration 3 (`0003_web_research_and_monitors`)**:
     - `page_monitors` table for persistent page watches.
     - `research_sessions` table for archived deep research dossiers.
     - Updated `ensure_schema_sync()` in [`backend/storage/migrations.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/storage/migrations.py) to reliably apply all pending migrations across synchronous connections.
  6. **Tool Registry & REST APIs**:
     - Tools added to [`backend/tools/registry.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/tools/registry.py): `WebSearchTool`, `FetchWebPageTool`, `SummarizePageTool`, `YouTubeTranscriptTool`, `DeepResearchTool`, `PageMonitorTool`.
     - REST routes added to [`backend/api/app.py`](file:///c:/Users/pc/OneDrive/Documents/Desktop/jarvis/backend/api/app.py): `/research/search`, `/research/fetch`, `/research/summarize`, `/research/deep`, `/research/youtube`, `/monitors/list`, `/monitors/create`, `/monitors/check`.

- **Consequences**:
  - JARVIS gains live, cited web research while maintaining CPU-only performance.
  - Zero risk of SSRF into loopback backend ports (e.g., Ollama `11434`, JARVIS `8000`) or local networks.
  - LLM prompt context is safeguarded against indirect prompt-injection via untrusted web data.
  - All operations comply with the established permission tiers and operating rules.
