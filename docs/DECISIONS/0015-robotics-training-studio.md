# 0015. Humanoid Robotics Research & Training Studio (Phase R2)

Date: 2026-10-24  
Status: Accepted  

## Context
JARVIS is evolving from a desktop operator assistant into a modular, locally operated humanoid robotics research and training platform. The target robot is the Unitree G1 (29 DOF humanoid from Google DeepMind MuJoCo Menagerie, BSD-3-Clause). The user requires an integrated "One Window" Training Studio experience matching the high-information-density dark aesthetic of humanoid robotics research platforms.

## Decisions

1. **Navigation Sidebar Exception (7th Section)**:
   - Added `robotics` section (`ROBOTICS`) with Bot icon to `NavigationSidebar.tsx`, with a documented exception to the previous 6-section UI-1 baseline.
   - Provided a "Pop out" capability allowing the Training Studio to be viewed in its own dedicated window (`/robotics/studio` or query param `?view=robotics_studio`).

2. **Decoupled Architecture & Process Isolation**:
   - Simulation and RL training run in the isolated Python runtime at `C:\Users\pc\JARVIS\robotics\.venv` (outside OneDrive), communicating with JARVIS FastAPI via an asynchronous JSON-lines IPC bridge.
   - Previews and telemetry stream at 20-30 Hz over authenticated WebSockets.

3. **G1 Actuation & Decimation**:
   - Leg actuation: 12 driven joints (6 per leg: hip pitch/roll/yaw, knee, ankle pitch/roll) controlled through scaled PD position targets.
   - Upper body: 17 joints (waist, arms) held in stable standing posture via default keyframe targets.
   - Physics timestep: 0.002s, decimation 10 -> 50 Hz policy control rate.

4. **Honest Viewport Status Labels**:
   - The Studio 3D viewport displays an un-faked, permanent mode banner:
     - In Gate A: `PD hold, no policy yet`.
     - In training: `LIVE PREVIEW: iteration N, deterministic policy` or `TRAIN ROLLOUT: one sampled env`.

5. **Hardware Budget & Worker Selection**:
   - CPU-only execution on 12-thread i5-12400F.
   - Resource guard limits training workers to at most 10 (reserving 2 cores for OS/HUD).
   - Throughput benchmark empirically selects 8 workers (peak throughput 304.8 policy steps/s).
   - Storage capped at 5 GB under `C:\Users\pc\JARVIS\robotics\data`.

## Consequences
- Core desktop remains completely responsive while humanoid simulation steps at >300 steps/s on CPU.
- Zero external network requests or paid cloud dependencies.
- Viewport displays true simulation state with zero synthetic mock data.
