# JARVIS Architecture Specification

## 1. Overview
JARVIS is designed as a local-first, modular, event-driven personal AI operating assistant for Windows. It couples a fast Python FastAPI asynchronous backend ("the Core") with a React + Vite + TypeScript futuristic HUD frontend.

```
       +-------------------------------------------------------------+
       |               React + Vite + TS Futuristic HUD              |
       |  (Central Orb, Streaming Chat, Status, Kill Switch, Panels) |
       +------------------------------+------------------------------+
                                      | WebSocket / REST (127.0.0.1)
                                      | Session Token Authenticated
       +------------------------------v------------------------------+
       |                   FastAPI Backend ("Core")                  |
       |                                                             |
       |  +--------------------+     +----------------------------+  |
       |  |  Typed Event Bus   | <-> | Security & Permission Eng. |  |
       |  |  (Trace ID routed) |     | (T0 - T4, Audit, KillSw.)  |  |
       |  +---------+----------+     +--------------+-------------+  |
       |            |                               |                |
       |  +---------v----------+     +--------------v-------------+  |
       |  |    Brain & Router  |     |       Tool Registry        |  |
       |  | (Ollama / Local LLM|     | (Pydantic schemas,         |  |
       |  |  Prompt library)   |     |  dry-run, safe execution)  |  |
       |  +---------+----------+     +--------------+-------------+  |
       |            |                               |                |
       |  +---------v----------+     +--------------v-------------+  |
       |  |   Memory & SQLite  |     |      Windows Adapter       |  |
       |  | (FTS5 + Embeddings)|     | (psutil, pywin32, pycaw)   |  |
       |  +--------------------+     +----------------------------+  |
       +-------------------------------------------------------------+
```

## 2. Core Subsystems

### 2.1 Backend Core (`backend/core/`)
- **Event Bus**: Typed event emitter and subscriber system attaching a unique `trace_id` to every user turn, tracking perception -> reasoning -> permission -> execution -> audit.
- **Config**: Layered, strictly typed configuration powered by Pydantic Settings (Defaults -> Config File -> Environment Variables).
- **Logging**: Structured JSON/console logging with trace ID propagation and automated secret redaction.

### 2.2 Brain & Router (`backend/brain/`)
- Model routing layer directing requests based on task (Fast Chat, Planning, Tool Calling, Embeddings).
- Interacts locally via HTTP with Ollama running at `127.0.0.1:11434`.
- Enforces prompt injection sanitization on all context inputs.

### 2.3 Security Engine (`backend/security/`)
- Evaluates incoming tool requests against active Autonomy Level (`Ask-Everything`, `Balanced`, `Turbo`) and Permission Tiers (T0–T4).
- Maintains an append-only audit log with redaction.
- Manages the emergency Kill Switch state.

### 2.4 Tool Registry (`backend/tools/`)
- Strictly defined Pydantic input/output models.
- Execution via direct Python adapters or executable argument lists (`[exe, arg1, arg2]`), **never** raw shell strings.

### 2.5 Memory (`backend/memory/`)
- SQLite database configured with Write-Ahead Logging (WAL) mode.
- FTS5 full-text search combined with local embedding vector storage.

### 2.6 Frontend (`frontend/`)
- Single-page application built on React, Vite, and TypeScript.
- Real-time communication via WebSocket for token-by-token streaming, state transitions, audio feedback, and confirmation prompts.
