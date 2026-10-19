# ADR 0001: Phase 0 Foundations, Architecture, and Runtime Stack

- **Status**: Accepted
- **Date**: 2026-10-19
- **Context**:
  JARVIS requires a local-first, low-overhead, modular architecture that runs effectively on Windows 11 with an Intel i5-12400F CPU, 16 GB RAM, and an NVIDIA GT 610 GPU (no modern CUDA support). The system must support real-time audio streaming, WebSocket telemetry, typed tool execution, and local LLM orchestration via Ollama.
- **Decision**:
  1. **Backend**: Python 3.11 with FastAPI and Uvicorn. Python 3.11 provides maximum compatibility with Windows wheels for ML packages (faster-whisper, onnxruntime, silero-vad) while delivering solid performance and typing support.
  2. **Configuration**: Layered Pydantic v2 Settings (defaults -> `config/config.json` -> `.env`).
  3. **Frontend**: React 19 + TypeScript + Vite. Fast HMR, minimal footprint, robust typing.
  4. **Linting & Testing**:
     - Python: Ruff (fast linting/formatting), Mypy (type validation), Pytest (unit & integration tests).
     - Frontend: ESLint, Prettier, Vitest.
  5. **Inference Mode**: CPU-only via local Ollama instance running quantized models (e.g. Qwen 2.5 3B).
- **Consequences**:
  - Python 3.11 avoids wheel compilation issues that newer Python 3.13/3.14 versions face on Windows with ML binaries.
  - Strict typing in both backend (Pydantic/Mypy) and frontend (TypeScript) catches schema drift early.
  - CPU-only execution requires careful benchmarking of model latency and context sizes in Phase 2.
