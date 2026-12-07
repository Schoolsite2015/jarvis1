# Security Policy

## Architecture & Security Guarantees

JARVIS is built as a local-first Windows operating assistant with strict privilege, network, and execution boundaries:

- **Loopback Isolation**: Core HTTP/WebSocket APIs bind strictly to `127.0.0.1` with session token authentication, strict `Host`/`Origin` checks, and CORS restrictions.
- **No Shell Execution From Model Text**: Model outputs are never passed to `cmd.exe`, `powershell.exe`, `bash`, `eval()`, or `subprocess(..., shell=True)`. Executables run only via allowlisted argument lists.
- **Permission Tiers (T0–T4) & Confirmation Broker**:
  - **T0/T1**: Read-only or allowlisted local operations.
  - **T2**: State-modifying operations require preview and confirmation (unless covered by a time-bounded scoped Trust Grant).
  - **T3/T4**: External communications (messages, calls, uploads) and destructive actions **always** require explicit confirmation; they cannot be bypassed by Trust Grants or Turbo mode.
  - **FORBIDDEN**: Credential extraction, stealth capture, auth/CAPTCHA bypass, and privilege escalation are permanently blocked.
- **Tainted Turn Demotion**: Turns that ingest untrusted external content (web pages, documents, screen text) demote T1 auto-execution to require explicit confirmation.
- **Secret Storage**: Session tokens, provider API keys, and vault records are stored outside cloud-synced folders under `%LOCALAPPDATA%\JARVIS\secrets` using Windows DPAPI / OS credential protection. Never commit `.env` or secret files.

## Reporting a Vulnerability

If you discover a security issue, **please do not open a public GitHub issue with exploit details**.

1. Use GitHub's **Private Vulnerability Reporting** ("Security → Advisories → Report a vulnerability") on `Schoolsite2015/jarvis1`, or
2. Contact the maintainer via the repository profile (`@Schoolsite2015`) with reproduction steps, affected component/route, and impact assessment.

We aim to acknowledge reports within 72 hours and coordinate a fix before public disclosure.
