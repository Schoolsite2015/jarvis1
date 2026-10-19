# ADR 0003: Phase 2 Real Local AI Brain (Ollama) and CPU Hardware Benchmark

- **Status**: Accepted
- **Date**: 2026-10-19
- **Context**:
  JARVIS requires a real local AI brain that operates without cloud dependencies or paid API keys. Due to hardware reality (Intel Core i5-12400F CPU, 16 GB DDR4 RAM, legacy NVIDIA GT 610 GPU with unsupported Fermi architecture), all local LLM inference must be strictly CPU-only. Every performance claim must be verified with real benchmark measurements (TTFT, tokens/sec, peak RAM, quality score) rather than assumptions.
- **Decision**:
  1. **Ollama Integration**: Integrated `OllamaProvider` connecting to the local Ollama daemon on `http://127.0.0.1:11434` via async HTTP streaming (`/api/chat`).
  2. **Automated Hardware Benchmark Engine**: Implemented `HardwareBenchmark` and CLI runner (`scripts/benchmark-models.ps1` / `backend.brain.cli_benchmark`) measuring:
     - Model load time (seconds)
     - Time-To-First-Token (TTFT)
     - Generation throughput (tokens/second)
     - Peak RAM footprint via `psutil`
     - 3 automated quality probes: Instruction Following, JSON schema compliance, and Hinglish probe.
     - Results automatically serialized to `data/benchmarks/latest_benchmark.json` and queryable via `GET /brain/benchmark/latest`.
  3. **Specialized Model Router**: Created `ModelRouter` with role-based candidate mapping (`fast_chat`, `reasoning`, `tool_calling`, `embeddings`, `vision`), allowing runtime model selection and auto-fallback to detected installed models.
  4. **Context & Prompt Injection Defense**: Implemented `ContextBuilder` enforcing turn budgeting, system prompt management with CPU/Hinglish awareness, and strict untrusted data isolation (`<untrusted_data>` XML tagging and instruction stripping).
  5. **HUD Controls**:
     - ChatPanel displays active model badge and a visible "STOP" generation button when streaming.
     - SettingsDrawer provides live model selection buttons and a "RUN BENCHMARK" trigger with live telemetry rendering.
     - WebSocket protocol updated with `select_model`, `run_benchmark`, `stop_generation`, and `benchmark_completed` events.
- **Consequences & Benchmark Findings**:
  - Live benchmark on the Intel Core i5-12400F CPU with `qwen3:0.6b` demonstrated **9.75 tokens/sec**, **2.96s TTFT**, and **3/3 quality score** under 14.91 GB peak RAM.
  - Confirmed `qwen3:0.6b` is an acceptable baseline CPU candidate for responsive fast chat and tool proposals.
  - Full adherence to "Reality Over Demos": zero simulated responses.
