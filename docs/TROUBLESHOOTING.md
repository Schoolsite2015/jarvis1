# JARVIS Troubleshooting Guide

## 1. PowerShell Execution Policy
If PowerShell blocks running scripts:
```powershell
# Set policy for current user process
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

## 2. Port Conflicts (Ports 8000 and 5173)
If port 8000 (Backend) or 5173 (Frontend) is already in use:
```powershell
# Check what is listening on port 8000
Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | Select-Object OwningProcess, State

# Stop conflicting process if necessary
Stop-Process -Id <PID> -Force
```
Alternatively, adjust `JARVIS_PORT` or `JARVIS_FRONTEND_PORT` in your `.env` file.

## 3. Python Virtual Environment Issues
Ensure Python 3.11 is used:
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

## 4. Ollama Service Connection
If Ollama commands return `could not connect to a running Ollama instance`:
```powershell
# Start Ollama service in the background
Start-Process ollama -ArgumentList "serve"
# Verify status
ollama list
```

## 5. Secret Scanner Warnings
If pre-commit or git prevents a commit due to suspected secrets:
- Verify that no API keys or passwords are in staged files.
- Place actual credentials only in local Windows Credential Manager or untracked `.env`.

## 6. OneDrive Cloud Sync Warning
If the backend logs `PROJECT / DATA IS INSIDE ONEDRIVE`:
- OneDrive sync creates file lock collisions on SQLite WAL files, slows down Python venvs, and leaks conversation data to cloud storage.
- Move the workspace to a local drive path such as `C:\dev\jarvis`.

## 7. API 401 Unauthorized / Handshake Refusal
If REST calls return `401 Unauthorized` or WebSocket handshake fails with `1008 Policy Violation`:
- Ensure the `Authorization: Bearer <token>` header is supplied.
- Retrieve the session token from `%LOCALAPPDATA%\JARVIS\secrets\session_token.txt` or configure `JARVIS_SESSION_TOKEN`.
- Query strings (`?token=...`) are explicitly rejected for security.

## 8. Win32 GDI Screen Capture Failures
If screen captures fail or return `(None, 0, 0)`:
- Windows GDI display surfaces are only available in active, logged-in desktop sessions.
- In SSH, background service, or locked-screen sessions, screen capture gracefully and honestly reports unavailability.
