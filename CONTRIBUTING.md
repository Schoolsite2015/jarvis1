# Contributing to JARVIS

Thank you for your interest in contributing to JARVIS. Please read [AGENTS.md](AGENTS.md) and [SECURITY.md](SECURITY.md) before opening a pull request.

## Local Development Setup

### Prerequisites
- Windows 10/11 64-bit
- Python 3.11+ (`py -3.11`)
- Node.js LTS (v20+) & npm
- Git
- Ollama (`127.0.0.1:11434`) for local model inference

### Bootstrap
```powershell
.\scripts\setup.ps1
```

Or manually:
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install types-psutil
cd frontend
npm ci
```

Copy `.env.example` to `.env` for local overrides. **Never commit `.env`, databases, or local secrets.**

## Verification Before Opening a PR

All pull requests should pass the core checks:

```powershell
# Backend security, lint, types, and tests
.\.venv\Scripts\detect-secrets.exe scan --baseline .secrets.baseline
.\.venv\Scripts\ruff.exe check backend --config backend\pyproject.toml
.\.venv\Scripts\mypy.exe backend --config-file backend\pyproject.toml
.\.venv\Scripts\pytest.exe -v -c backend\pyproject.toml backend\tests

# Frontend build & unit tests
cd frontend
npm run build
npm test
```

## Contribution Guidelines

1. **No Mocked/Faked Capabilities**: Do not stub or fabricate AI responses, tool execution, or hardware availability in production code paths.
2. **Auth Matrix Coverage**: Every new HTTP route or WebSocket message type must enforce authentication and be documented in [docs/API_AUTH_MATRIX.md](docs/API_AUTH_MATRIX.md).
3. **Preserve Permission Boundaries**: Never introduce `shell=True`, unvalidated path access, or bypasses for T3/T4 confirmation broker checks.
4. **Keep Changes Focused**: Match existing modular conventions (`backend/`, `frontend/`, `android/`, `robotics/`) and include focused unit/integration tests for any change.
