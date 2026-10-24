# PHASE 7B — WORLD BRIEFING, TOPIC MONITORING AND ALERTS (INCLUDING X AND ROBOTICS STATUS)

Read `AGENTS.md`, `docs/SECURITY_REVIEW.md`, `docs/OPERATOR.md`, `docs/CAPABILITIES.md`, and the Phase 7 research and Phase 10 briefing code first. All permanent rules apply: real functionality only, no fabricated data, raw evidence saved with Tee-Object under `docs\evidence\phase-7b-*`, every route authenticated and in the generated API_AUTH_MATRIX, separate commits, honest status labels, no process killing that you did not start. Do not start Phase 11, Phase 13, or any other phase.

## 1. GOAL

JARVIS tells me what is happening, by voice or text: "what happened today in India", "brief me on AI news", "what's new on my watchlist", "morning briefing", plus alerts when something on my watchlist breaks. It must be useful every day and truthful. **It must never claim to know "everything"**: every briefing states which sources were actually read, when, and which failed.

## 2. SOURCES (verify everything before building; do not rely on memory for URLs, prices or terms)

1. **RSS/Atom feeds** (default tier, free, no keys): build a configurable feed list. Propose defaults for: top India news, world news, technology, AI, education (CBSE and UP board news), business/markets, science, and Varanasi/Uttar Pradesh local news; plus official sources (PIB press releases, RBI, SEBI) and Hacker News via its official API. For every proposed feed, **fetch it live, verify it parses and is current, record its URL, publisher, language and terms/robots status**, and drop anything that fails. Show me the verified list before enabling it. Never scrape pages that have no feed or API; never bypass paywalls, logins or captchas; for paywalled items show headline, snippet and link only.
2. **X (Twitter)**, optional and OFF by default: only through the **official X API with my own key**. Before building, read the current official X API documentation and pricing (the tiers and pay-per-use costs have changed repeatedly) and write the verified numbers, rate limits and terms into `docs/X_API.md` with the access date. Implement a **hard monthly spend cap in rupees and in estimated API units**, a cost estimate shown before each run, a live usage meter in Settings, and automatic refusal when the cap is reached. Watchlist = accounts, hashtags and search queries that I choose. Store only what is needed (post id, text, author handle, time, URL). Do not scrape X, do not use unofficial libraries, do not try to bypass the API.
3. **Optional open datasets** (for example GDELT) only if you verify they are free, reliable and allowed; otherwise skip and say so.
4. **Robotics status**: if robotics experiments exist, the briefing includes a "Robotics" section from the real experiments database (latest job, status, iteration, fall rate, last evaluation result). If none exist, it says "no robotics experiments yet". Never invent numbers.

## 3. PIPELINE

fetch → validate → normalize → deduplicate (canonical URL plus title similarity) → rank (recency, source reliability tier I can edit, watchlist match) → cluster into stories → summarize → store → deliver.

- **Safety of fetching**: reuse the hardened fetcher (SSRF guards, redirect revalidation, size caps, timeouts, content-type allowlist, robots.txt, per-domain rate limits, identifying User-Agent). Parse XML with `defusedxml` (no XML entity expansion). All feed and post text is **untrusted data**: taint tracking applies, tool-call syntax is neutralized, and instructions inside feed items never trigger anything.
- **Truthful summaries on a small local model**: summaries must be grounded. Build summaries extractively first (lead sentences and key facts from the source text), allow at most a short abstractive rewrite with the local model, then run a **grounding check**: every number, name and date in the summary must appear in the source text, otherwise that sentence is removed or flagged. Label each item as "source text", "model summary (grounded)" or "unverified". Never present model analysis as fact.
- **Confidence labels**: a story is "confirmed" only with at least two independent sources or an official source; otherwise "single source" or "unconfirmed/rumour". Flag conflicting figures between sources instead of choosing silently.
- **Markets**: report what sources say; no recommendations and no predictions.
- **Languages**: English by default; Hinglish/Hindi summaries optional and clearly marked as model-generated with possible errors. Keep original headlines untouched.

## 4. BRIEFINGS AND ALERTS

- Morning and evening briefings run through the existing scheduler (times editable, default 07:30 and 21:00 Asia/Kolkata), delivered to the HUD, Windows toast and voice using the existing notification dispatcher, including robotics status and today's reminders and due items.
- On-demand: "what's happening with <topic>", "news today in India", "latest AI news", "what changed since this morning". Responses show sources with links and times.
- **Alerts** for watchlist keywords: severity levels, dedupe, rate limits, quiet hours (default 23:00 to 07:00), digest mode when many items arrive, per-source mute. No alert spam.
- Everything shows a visible **"this request left your machine"** indicator listing which hosts were contacted. Offline mode shows cached items with their age and says the data may be old.

## 5. STORAGE, PRIVACY, SECURITY

- Tables for sources, items, stories, briefing runs, alert rules and X usage, with retention (default 30 days, editable), disk caps, and inclusion in "forget everything" with marker-byte tests.
- The X key (and any other key) is stored in the **Windows Credential Manager through `keyring`**, never in files, the database, logs, or the browser; redact it everywhere; test that it never appears in logs or API responses.
- All new routes authenticated, added to the generated auth matrix with tests. Fetch jobs are T0 (outbound read only) and show up in the audit log. Nothing in this phase can execute T2+ actions.

## 6. UI (follow the UI-1 clean design; no new top-level sections)

- **HOME → Today sidebar**: top five headlines with source and age, a "brief me" button, and robotics status when available.
- **TASKS → Briefings**: add a "World" view with briefing history, topic filters, story detail with sources, confidence labels and conflicts.
- **SETTINGS → Sources**: feed manager (add/remove/test feed, shows last fetch and errors), source reliability tiers, topics watchlist, quiet hours, alert rules, X setup (key entry through a secure field, cap, usage meter, off/on), data retention.
- Honest empty and error states ("—", "feed unreachable since <time>"). Vitest tests, Playwright at 1366x768 with screenshots, axe 0 violations, zero external requests from the browser itself (all fetching happens in the backend).

## 7. TESTS AND EVIDENCE

Unit tests: RSS/Atom variants including malformed, huge, and XML-entity-bomb files; dedupe; ranking; clustering; grounding check (ungrounded sentence removed); confidence labels; conflict flagging; prompt-injection payloads in titles, summaries and X posts (no tool call, no state change); quiet hours; digest mode; retention and wipe; keyring storage and redaction; X cost cap enforcement (a clearly labeled mock of the X API is allowed for CI; a real X test only if I supply a key and approve a small spend); scheduler job end to end; offline behavior.
**Real run on this PC**: fetch the verified feeds live and save the raw output (sources, fetch times, item counts, failures), generate a real morning briefing, and capture screenshots of the HUD showing real headlines with sources and timestamps. Run `scripts\test.ps1` and paste the raw output.

## 8. REPORT

Plan with risks first (feed terms, X pricing, small-model hallucination, source reliability bias, cost control). Then implement. Final report with the item-by-item checklist for sections 2-7, honest Done / Partial / Not done, the verified feed list, the verified X API facts with access date, and the manual steps I must do. Stop and wait for my approval.
