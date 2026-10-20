# ADR 0011: Security Hardening, Honesty Audit, and Gap Closure (Phase 9.5)

## Status
Accepted

## Context
During an audit of Phases 0 through 9, several security and honesty gaps were identified:
1. Endpoints were reachable locally without credentials; WebSocket used a hardcoded default token.
2. Cross-origin HTML form POST (`text/plain` / `multipart/form-data`) and DNS rebinding posed potential unauthorized execution vectors.
3. Cryptographic export in conversation storage was unstandardized, requiring standard library cryptographic primitives (AES-256-GCM + PBKDF2HMAC >= 600,000 iterations).
4. Headless CI / agent executions encountered Win32 GDI screen capture limitations that required honest fallback reporting `(None, 0, 0)` rather than synthesized bitmaps.
5. Inconsistent configuration roots (`pyproject.toml` at both root and `backend/`) led to divergent mypy/ruff/pytest settings.
6. Local desktop project resides in a synced OneDrive directory (`C:\Users\pc\OneDrive\Documents\Desktop\jarvis`), creating SQLite WAL lock risks and cloud sync privacy exposure.

## Decision
1. **Universal Bearer Token & Handshake Authentication**: Mandate a 32-byte cryptographic session token stored in `%LOCALAPPDATA%\JARVIS\secrets\session_token.txt` with user-only ACLs (`icacls`). Authenticate all REST routes (except minimal `/health`) and enforce subprotocol or first-message auth on WebSocket handshakes. Reject query string tokens.
2. **Host & Origin Allowlists**: Enforce `HOST_ALLOWLIST_PATTERN` (`127.0.0.1` and `localhost` only). Prohibit `test` and `testserver` in production mode.
3. **Strict Content-Type Enforcement**: Require `application/json` for state-changing requests, and restrict `multipart/form-data` exclusively to allowlisted upload endpoints (`/voice/stt/transcribe`).
4. **Standard Cryptography**: Implement AES-256-GCM encryption with PBKDF2-HMAC-SHA256 at 600,000 iterations using the Python `cryptography` library. Maintain backward compatibility by recording KDF iterations in export payloads.
5. **Unified Configuration**: Maintain `backend/pyproject.toml` as the single source of truth for Ruff, Mypy, and Pytest. Remove global `ignore_missing_imports = true` in favor of explicit per-module overrides for untyped third-party packages.
6. **Confirmation Broker & Tainted Turn Privilege Demotion**: T3 and T4 actions strictly require approval tickets; turns ingesting untrusted web text are marked tainted and demote T1 auto-allow to require confirmation.
7. **OneDrive Migration Alert**: Trigger runtime warnings when executing inside OneDrive sync paths, prompting migration to `C:\dev\jarvis`.

## Consequences
- Every API endpoint is authenticated and protected against DNS rebinding, cross-site forms, and unauthorized local processes.
- Zero custom cryptography: standard AES-256-GCM + PBKDF2 with 600K iterations.
- Single configuration file guarantees that linting, typing, and testing are identical across all tools.
- Raw evidence files (`docs/evidence/phase-9.5-*.txt`) document all test executions without manual modification.
