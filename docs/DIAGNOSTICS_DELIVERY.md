# Desktop diagnostics milestone — 2026-10-26

## 1. Summary

Settings now requests live backend diagnostics and creates a real SQLite snapshot through the existing backup endpoint. Failed requests are displayed as failures. Model choices come from actual discovery; the disconnected role selectors were replaced with a read-only backend configuration. The model benchmark uses Ollama's completed-response token counts and generation duration; time to first text starts with visible content rather than empty/thinking frames. Measurements and CLI output files live in local AppData.

Final native QA found that the initial window bounds could extend beyond the current monitor in a multi-monitor session. Windows maximization made the composer visible immediately. The host now starts maximized so Windows fits it to the actual working area; normal restore/resize controls remain available.

## 2. Files changed

The existing benchmark and CLI, authenticated benchmark-history handler, SQLite backup naming, settings API client, both settings views, shared benchmark result panel, protocol/UI tests, and `scripts/verify_diagnostics.py`. Concurrent application discovery/operator changes are excluded from this milestone.

## 3. How to run and verify

Open **Settings → Models & Brain** to run the installed model benchmark or see its saved result. **System Health → Run Diagnostics** reads live server/AI/security/memory status. **Data & Privacy → Snapshot Now** reports the actual backup path after completion. Repeated snapshots use distinct reserved filenames.

The command-line equivalent is:

```powershell
.venv\Scripts\python.exe -u -m backend.brain.cli_benchmark qwen3:0.6b
```

## 4. Tests

Protocol tests mock Ollama responses to distinguish real token counts from chunk counts, ignore thinking frames, reject missing statistics/failed streams, honor emergency stop, and refuse substituting another model for an unavailable requested model. UI tests cover the benchmark callback, legacy measurement labeling, live diagnostics, and backup success/failure. Real SQLite tests verify authentication, backup integrity, and preservation of two snapshots created in the same second.

The full required `scripts/test.ps1` pipeline ran from an isolated export of this milestone's source, excluding concurrent operator edits. Ruff and Mypy (134 files), the production build/token check, all 46 frontend tests, and robotics unittests passed. Backend results were **347 passed, 2 failed** (robotics stress timeouts). Both robotics browser acceptance scripts failed to connect to their test web server. The overall pipeline returned failure. Its unchanged raw output is `docs/evidence/diagnostics-pipeline.txt`.

The final focused benchmark/storage suite passed **27 tests** (`diagnostics-focused.txt`). Protocol/UI test fixtures are labeled as mocked; the snapshot checks use actual SQLite files. The production UI check uses real authenticated HTTP/WebSocket services and a recorded real model measurement.

The final role-display freshness adjustment was followed by another production build and the nine settings diagnostic UI tests (`diagnostics-final-ui-tests.txt`). The separate robotics timeout recheck passed the 20-client case but still failed cancellation recovery (`diagnostics-robotics-recheck.txt`); it does not clear the failed full pipeline.

## 5. Evidence

These commands capture actual output; evidence files are retained unchanged:

```powershell
.venv\Scripts\python.exe -u -m backend.brain.cli_benchmark qwen3:0.6b *>&1 | Tee-Object -FilePath docs\evidence\diagnostics-real-benchmark.txt
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe -u scripts\verify_diagnostics.py *>&1 | Tee-Object -FilePath docs\evidence\diagnostics-real-ui.txt
& scripts\test.ps1 *>&1 | Tee-Object -FilePath docs\evidence\diagnostics-pipeline.txt
```

The UI integration harness uses a production build and an isolated real backend. It supplies real session bootstrap values in place of the native bridge; it does not test a human microphone or native window lifecycle. It verifies the rendered server address, returned backup path, disk existence and SQLite integrity, and restored real benchmark measurements after reload. Screenshots stay under `%LOCALAPPDATA%\JARVIS\development-evidence`.

The final controlled, warmed `qwen3:0.6b` CPU sample reported **81 output tokens, 37.89 tokens/second, 0.443 seconds to first visible text**, a 2.14-second warm-up request, and 0.844 GB sampled Ollama process-family RSS. Ollama's running-model endpoint independently reported `size_vram=0` (`diagnostics-cpu-status.txt`). These are single-run diagnostic values; they are not a guarantee for full conversations with longer context.

## 6. Not done / limitations / known issues

This repairs diagnostic accuracy; it does not establish broad model competence. The three smoke probes are explicitly labeled as such. Measured first-text latency can still be slow, and host load/cache state affect individual runs. Memory is sampled process-family RSS rather than continuously sampled peak or unique physical memory. The legacy `ram_peak_gb` wire field remains for compatibility and is accurately labeled in the UI.

Robotics acceptance remains outside this milestone and its phase gates. The isolated checkout excludes the user's uncommitted robotics edits. Its browser scripts received `ERR_CONNECTION_REFUSED` at port 5173; two bridge stress cases timed out at 10 and 5 seconds. The preceding run passed all 348 then-present backend cases; the last added case verifies same-second snapshot preservation. The final full run is retained as failed rather than replaced by a filtered success. Android and phone calls remain unimplemented.

## 7. Security and privacy notes

No new endpoint or WebSocket message type was added. Existing authentication remains required for history/status/backup routes. Benchmarks use only an explicitly installed model, bounded CPU inference requests, no tools, and no downloads. Emergency stop is checked between stages and streaming frames. Snapshot filenames are reserved exclusively to prevent overwriting an earlier backup. Tests use separate databases and credentials outside OneDrive.

## 8. Decisions and deviations

Reused existing backend operations instead of retaining fixed diagnostic success text or scheduling an unsupported backup job. Benchmark throughput follows [Ollama's usage metrics](https://docs.ollama.com/api/usage): completed output-token count divided by generation time in seconds. Request options follow its [chat API](https://docs.ollama.com/api/chat). A warm-up request is labeled separately from cold model load time. Older records without a verified measurement source prompt a rerun rather than displaying their chunk counts as token throughput.

## 9. Proposed next phase ("Approved to continue?")

Ordinary continuation is already approved. Prioritize lower first-text latency and persisted model selection while the separate operator chat finishes its application discovery/execution work. Android device/version verification and explicit pairing are still required before real phone acceptance tests.
