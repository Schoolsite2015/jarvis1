# ADR 0002: Phase 1 Application Shell, WebSocket Telemetry, and Futuristic HUD

- **Status**: Accepted
- **Date**: 2026-10-19
- **Context**:
  JARVIS requires an application shell and a futuristic HUD that can handle real-time streaming tokens, telemetry broadcasts, emergency kill switch overrides, and clear state transitions, while maintaining the non-negotiable principle: "Reality Over Demos".
- **Decision**:
  1. **WebSocket Protocol**: Implemented `/ws` on FastAPI with session-token authentication. The protocol handles heartbeat pings, system metrics broadcasts, kill-switch overrides, autonomy mode updates, and streaming chat messages.
  2. **Central Core Orb**: Developed a multi-layered SVG and CSS radial-glow widget reflecting 5 core states: `idle` (steady cyan), `listening` (teal pulse), `thinking` (violet rotation), `speaking` (sky-blue oscillation), and `error` (crimson warning).
  3. **Accessibility & Reduced Motion**: Integrated `@media (prefers-reduced-motion: reduce)` media query rules in `index.css` to disable heavy rotations and rapid flashes for accessibility compliance.
  4. **Emergency Kill Switch**: High-visibility UI button and global hotkey `Ctrl+Shift+K` wired directly to backend state and frontend input disabling.
  5. **Honest Phase Representation**: Features not yet built (Local Brain in Phase 2, Persistent Tasks in Phase 3, Speech in Phase 4) are visibly labeled "Not connected yet" with clear phase indications rather than mock data.
- **Consequences**:
  - Frontend auto-reconnects with exponential backoff if the backend restarts.
  - Complete traceability and testability with 16 backend tests and 8 frontend tests.
