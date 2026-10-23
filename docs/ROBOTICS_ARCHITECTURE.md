# JARVIS Autonomous Humanoid Robotics Research, Simulation & Training Platform
## Architecture Specification & Implementation Plan

**Author:** JARVIS Core Team & Senior Robotics/RL Architect  
**Status:** Approved for Implementation  
**Hardware Target:** Intel Core i5-12400F (6C/12T, 16 GB RAM), NVIDIA GT 610 (2 GB, legacy Fermi - CPU-only inference/physics), Windows 11  
**Robotics Environment:** `C:\Users\pc\JARVIS\robotics\.venv` (Python 3.11.9, MuJoCo 3.17.0, Gymnasium 1.4.0, Stable-Baselines3 2.9.0, PyTorch 2.14.1+cpu)  
**Main JARVIS Environment:** `c:\Users\pc\OneDrive\Documents\Desktop\jarvis\.venv` (Python 3.11.9, FastAPI 0.148.0, Playwright 1.64.0, ONNXRuntime 1.31.0)  

---

## 1. System Overview

The JARVIS Humanoid Robotics Research Platform expands JARVIS from a desktop assistant into an autonomous, locally operated humanoid robotics research, simulation, and self-improving training platform.

### Core Architectural Principles
1. **Decoupled Execution & Runtime Isolation**: The compute-heavy physics simulation and RL training loops run in the dedicated robotics runtime environment (`C:\Users\pc\JARVIS\robotics`), outside cloud-synced folders, while JARVIS Core orchestrates experiments, provides natural language translation, manages the approval queue, and visualizes progress.
2. **Reality Over Demos**: Every training step, reward curve, policy checkpoint, and simulation rollout corresponds to actual physics executed in MuJoCo. No simulated progress, fake typing, or fabricated improvements.
3. **CPU-First Optimization**: Because the installed GPU (NVIDIA GT 610) does not support modern CUDA compute, all physics and neural policy evaluation/updates are vectorized and optimized for the 12-thread Intel i5-12400F CPU with controlled threadpools, compact MLP architectures, and configurable compute budgets.
4. **Autonomous Code-Test-Fail-Fix-Retrain Loop**: An experiment engine that translates high-level user goals into formal reward structures, runs static analysis and unit tests on candidate code, trains policies with SB3, evaluates candidates against fixed baselines on held-out seeds, and accepts/rejects changes autonomously within explicit safety bounds.
5. **Multi-Mode Visualization**:
   - Native interactive 3D desktop window (`mujoco.viewer.launch_passive`) with full user camera rotation, zoom, stepping, pause/resume.
   - Offscreen frame capture via `mujoco.Renderer` for streaming live views into the JARVIS HUD web panel.
   - Headless high-throughput training with periodic evaluation rollouts.

---

## 2. System Architecture

```mermaid
flowchart TD
    User["User Natural Language Objective"] --> Chat["JARVIS Chat & Agent Orchestrator"]
    Chat --> ExpManager["Robotics Experiment Manager (backend/robotics)"]
    
    subgraph JARVIS Core ["JARVIS Core (127.0.0.1:8000)"]
        ExpManager --> TaskStore["Persistent Experiment Database (SQLite WAL)"]
        ExpManager --> AuthBroker["Confirmation Broker & Security Tiers"]
        ExpManager --> WS["WebSocket Broadcaster (ws_manager)"]
        WS --> HUD["Frontend HUD (Humanoid Robotics Panel)"]
    end

    subgraph Robotics Runtime ["Robotics Runtime (C:\\Users\\pc\\JARVIS\\robotics)"]
        ExpManager <--> Bridge["Robotics Subsystem Bridge / Worker"]
        Bridge --> Loader["Model Loader & Inspector"]
        Bridge --> Sim["MuJoCo Simulation Engine"]
        Sim --> Viewer["Native MuJoCo Viewer (3D Window)"]
        Sim --> Offscreen["Offscreen Frame Renderer (RGB Stream)"]
        Bridge --> Gym["Gymnasium Humanoid Environments"]
        Gym --> RL["Stable-Baselines3 PPO Trainer"]
        RL --> Checkpoints["Versioned Policy Checkpoints (.zip / .onnx)"]
    end
```

---

## 3. Directory Layout and Module Boundaries

```
jarvis/
├── docs/
│   ├── ROBOTICS_ARCHITECTURE.md        <-- This specification
│   ├── evidence/                       <-- Raw command and test evidence logs
│   └── API_AUTH_MATRIX.md              <-- Endpoint security registry
├── robotics/                           <-- Robotics source code (git-tracked)
│   ├── __init__.py
│   ├── models/                         <-- Robot models and inspection
│   │   ├── __init__.py
│   │   ├── loader.py                   <-- Robust MJCF/URDF loader & validator
│   │   ├── inspector.py                <-- Comprehensive kinematics & limits inspector
│   │   └── assets/                     <-- Built-in humanoid & benchmark models
│   │       ├── humanoid.xml            <-- Standard 17-actuator 3D humanoid
│   │       └── test_humanoid.xml       <-- Fast sanity-check humanoid
│   ├── simulation/                     <-- Physics simulation engine
│   │   ├── __init__.py
│   │   ├── engine.py                   <-- MuJoCo step, reset, perturbation, state
│   │   ├── viewer_manager.py           <-- Non-blocking interactive 3D viewer window
│   │   └── renderer.py                 <-- Offscreen frame capture for HUD stream
│   ├── envs/                           <-- Gymnasium task environments
│   │   ├── __init__.py
│   │   ├── base_humanoid_env.py        <-- Common observation, action, reward base
│   │   ├── standing_env.py             <-- Milestone 15: Upright standing task
│   │   ├── balance_recovery_env.py     <-- Milestone 15: Disturbance rejection task
│   │   └── walking_env.py              <-- Milestone 16: Forward walking benchmark
│   ├── training/                       <-- RL experiment runner
│   │   ├── __init__.py
│   │   ├── trainer.py                  <-- SB3 PPO runner with live metrics callback
│   │   ├── curriculum.py               <-- Multi-stage task progression
│   │   └── checkpoint_manager.py       <-- Versioned policy storage & rollback
│   ├── evaluation/                     <-- Baseline vs Candidate comparator
│   │   ├── __init__.py
│   │   └── evaluator.py                <-- Fixed-seed statistical evaluator
│   └── tests/                          <-- Robotics unit & integration test suite
│       ├── __init__.py
│       ├── test_model_loader.py
│       ├── test_model_inspector.py
│       ├── test_simulation_engine.py
│       └── test_renderer.py
├── backend/
│   └── robotics/                       <-- JARVIS Core integration
│       ├── __init__.py
│       ├── bridge.py                   <-- Subprocess & service orchestrator
│       ├── router.py                   <-- Authenticated FastAPI endpoints
│       └── storage.py                  <-- SQLite experiment & skill registry
└── frontend/
    └── src/components/
        └── HumanoidRoboticsPanel.tsx   <-- Integrated HUD panel
```

---

## 4. Hardware Baseline & Computational Budgeting

- **CPU Core Allocation**: The i5-12400F offers 6 performance cores (12 threads). Training will utilize up to 8 parallel environments or CPU worker threads, leaving 4 threads for JARVIS background services, OS responsiveness, and 3D rendering.
- **Memory Consumption**: MuJoCo humanoid simulation requires ~30 MB RAM per instance; 8 parallel vectorized environments require <500 MB RAM, well within the 5.24 GB free memory limit.
- **Inference Profile**: Neural network architectures default to compact Multi-Layer Perceptrons (MLPs), e.g., `[64, 64]` or `[128, 128]` with `tanh` activations, allowing >10,000 steps/second on CPU without GPU bottlenecks.

---

## 5. Security & Permission Tiering

In accordance with `AGENTS.md`:
- **T0 (Auto-allowed)**: Model inspection, reading simulation status, streaming telemetry metrics, querying past experiment logs.
- **T1 (Auto-allowed in Balanced mode)**: Launching headless simulation rollouts, taking snapshots, stepping local physics.
- **T2 (Preview + Confirmation required)**: Modifying experiment code, launching new long-running training jobs, updating reward weights, rolling back checkpoints.
- **T3/T4 (Explicit ticket confirmation)**: Exporting models to external storage, deleting past checkpoints or experiment history.

---

## 6. Implementation Roadmap & Milestones

1. **Milestone 1: Local Simulation & Model Inspection (Current Milestone)**
   - MuJoCo model loader with asset verification and clear error handling.
   - Comprehensive Model Inspector (kinematics, joint limits, actuators, sensors, timestep).
   - `SimulationEngine` with stepping, reset, state inspection, fall detection, and perturbation.
   - Interactive viewer manager (native 3D window) and offscreen RGB frame renderer.
   - Automated test suite verifying all simulation and inspection capabilities with raw evidence.

2. **Milestone 2: Real Reinforcement Learning Pipeline**
   - Gymnasium humanoid environment implementation (`reset`, `step`, obs/action space validation).
   - SB3 PPO training loop with CPU optimization and live metrics callback.
   - Checkpoint persistence, reloadability, and policy serialization.

3. **Milestone 3: Evaluation & Baseline Comparison**
   - Fixed-seed baseline vs candidate evaluation engine.
   - Statistical acceptance/rejection criteria (fall rate, upright duration, reward variance).

4. **Milestone 4: JARVIS Core & HUD Integration**
   - Authenticated FastAPI endpoints (`/api/robotics/...`) registered in `API_AUTH_MATRIX.md`.
   - Real-time WebSocket telemetry and offscreen frame streaming.
   - Integrated `HumanoidRoboticsPanel.tsx` in frontend HUD.

5. **Milestone 5: Autonomous Code-Test-Fail-Fix-Retrain Loop**
   - Experiment generator, test diagnostic parser, automated code modifier, and rollback manager.

6. **Milestone 6-8: Full Humanoid Curriculum & Persistence**
   - Standing (Stage B), Balance Recovery (Stage C), Forward Walking (Stage E).
   - Skill library, ONNX export, and long-term experiment persistence.
