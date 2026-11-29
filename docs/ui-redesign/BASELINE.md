# Phase 0 — Safety Net & Baseline Record

- **Branch:** `ui-redesign` (created from `codex/desktop-assistant` HEAD `48a5ad8`)
- **Safety Tag:** `pre-redesign` at commit `48a5ad8`
- **Full Pre-Redesign Backup:** `%LOCALAPPDATA%\JARVIS\backups\pre-redesign\` (includes full `frontend/` working-tree copy excluding `node_modules`/`dist`, plus `pre-redesign-staged.patch` and `pre-redesign-unstaged.patch`).
- **Before Screenshots (`docs/ui-redesign/before/`):** 28 screenshots across all 9 nav sections (`home`, `calls`, `forms`, `tasks`, `activity`, `memory`, `research`, `robotics`, `settings`) at `1280x720` and `1920x1080`, plus secondary sub-tabs at `1280x720`, captured with `0` console errors and `0` page errors against the compiled production bundle (`frontend/dist`) and live isolated FastAPI server.

## Baseline Build & Test Status (Recorded Prior to UI Changes)

- **Frontend Production Build (`npm run build` / `tsc -b && vite build`):** PASS (`0` TypeScript errors, `0` session tokens in bundle).
- **Frontend Vitest (`vitest run`):** PASS (`25` test files, `138` tests passed).
- **Security / Static Checks (`scripts/test.ps1` `[1/7]`–`[4/7]`):**
  - `detect-secrets`: PASS
  - Ruff (`backend`): PASS
  - Mypy (`220` source files): PASS
  - Full Pytest (`backend/tests`): `890 passed, 1 warning`
- **Pre-existing Unrelated Robotics Failure (`scripts/test.ps1` `[8/9]`):**
  - `scripts/test_robotics_fix3_mesh_accuracy.py` failed step-count assertion (`Expected step count 845, got 905`); robotics modules untouched before/during UI redesign.
