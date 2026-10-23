# ROBOTICS R2 — UNITREE G1 TRAINING STUDIO (ONE WINDOW, LIVE, REAL TRAINING ON CPU)

Read `AGENTS.md`, `docs/ROBOTICS_ARCHITECTURE.md`, `docs/SECURITY_REVIEW.md` and the earlier robotics master prompt first. Milestone 1 (loader, inspector, simulation engine, viewer, bridge, API) is accepted. All existing rules still apply: real functionality only, no fabricated metrics or animations, raw evidence saved with Tee-Object under `docs\evidence\robotics-r2-*`, every route authenticated and in the generated API_AUTH_MATRIX, T2+ actions through the ConfirmationBroker, separate commits, honest status labels. Simulation only. No hardware commands.

## 1. GOAL

I want to open ONE window in JARVIS and watch a **Unitree G1** humanoid being trained for real in MuJoCo: the robot in a 3D view on the left, and on the right a live panel with status, workers, counters, and charts. I want to see it fall, see the fall rate and push curriculum change, and see it improve over time, like a professional training dashboard. I will say things like "train the G1 to stand for 10 seconds" or "train it to walk forward", and JARVIS must turn that into a real experiment.

**Reference for the look** (the training dashboard at humanoidrobots.training, shown in my screenshot): dark near-black background, small monospace uppercase labels, a large viewport at left with two info lines at the top ("model unitree_g1", "viewport <mode label>"), and a right column with: a header row (status such as STARTING WORKERS / TRAINING / EVALUATING / PAUSED, a STOP control, "N workers"), a line "workers ready x / N", a 3x3 stat grid (ITERATION, TRAIN TIME, POLICY STEPS, EPISODE x of 10 s, FALLS, PUSH, STEPS/S, NOISE STD, KL / LR), a config line (workers x envs, joints driven, dt x decimation = control rate, policy feet), and stacked line charts (return/episode with episode length, then falls % with the push curriculum, both against train time) that show an honest empty-state sentence until the first episodes end.
Recreate this style with our own React components and CSS. **Do not copy their code, CSS, art, 3D assets, or policies**, do not scrape their site, and make no external network requests. Follow the UI-1 design rules (system fonts, readable sizes, axe 0 violations, no clipped text at 1366x768 and 1920x1080).

## 2. HARDWARE REALITY (do this before promising anything)

My PC: i5-12400F (6 cores / 12 threads), 16 GB RAM (only about 5 GB was free during your audit), about 19.8 GB free disk on C:, GT 610 (no usable CUDA). NVIDIA Isaac Lab and mjlab/MuJoCo-Warp need a modern NVIDIA GPU and are **not an option here**. Use **MuJoCo on CPU with multiprocess workers**.

First task: a **throughput benchmark** of the real environment (policy steps per second for 1, 2, 4, 6, 8, 10 workers x several envs per worker, with RAM per worker measured). Save the raw results. Then derive and report time estimates for the stand and walk tasks, labeled as estimates and with the assumptions. Do not promise walking will train quickly. Pick the default worker count from the measurements (target about 10 workers x 24 envs only if RAM and CPU allow; otherwise reduce automatically and say so).

Resource guard rails (enforced and tested): reserve at least 2 logical cores for the OS and HUD; run training workers at BELOW_NORMAL priority; refuse to start or auto-reduce workers if free RAM is below a configurable threshold; cap the robotics data directory (default 5 GB) with a retention policy (keep best, latest, and N periodic checkpoints; limit stored videos/trajectories); warn when disk is low; all robotics data lives outside OneDrive (under `C:\Users\pc\JARVIS\robotics\data`).

## 3. ROBOT: UNITREE G1

Import the G1 from the open **MuJoCo Menagerie** (`google-deepmind/mujoco_menagerie`, the unitree_g1 model). Verify the exact repository path, **read and record its licence**, pin the commit hash, copy only the required MJCF and mesh files with the licence text and attribution into `robotics/models/assets/unitree_g1/`, and record any modification you make (for example simplified collision geoms: keep foot-ground contact, disable self-collision between neighbouring links, document it). If the licence or files do not allow this, stop and tell me.
Run the model inspector and save the report (bodies, joints, actuators, limits, gains, timestep, keyframes, mesh dependencies).
Control design: the policy drives the **12 leg joints** (per leg: hip pitch, hip roll, hip yaw, knee, ankle pitch, ankle roll) through PD position targets; arms, waist and the rest are held at default with PD. Physics dt 5 ms with decimation 4 (policy at 50 Hz), unless the inspector shows a reason to change; document it.

## 4. ENVIRONMENT (real Gymnasium env plus a fast batched worker path using the same code)

- Observation (actor): base angular velocity, projected gravity, velocity command, joint positions relative to default, joint velocities, previous action. No privileged information for the actor (a critic may get extra state; document it).
- Action: scaled joint position offsets for the 12 driven joints, with limit checks and logging of clipping.
- Rewards (all components logged separately every iteration): linear velocity tracking, yaw rate tracking, upright/flat orientation, base height, action rate, joint torque/effort, joint position limits, foot slip, feet air time (for walking), termination penalty. Weights in a config file with documented defaults. Evaluation success is computed separately from the training reward.
- Termination: fall (base height or torso tilt beyond thresholds, documented), time limit as truncation (10 s).
- Randomization and curriculum: friction, small mass offset, random pushes with a push-magnitude curriculum (m/s) that increases only when performance allows; command curriculum: stand (zero command), then forward velocity ramp, then turning.
- Unit tests: spaces and shapes, reset, step, seed determinism, termination and truncation, each reward component, action clipping, push application, 100-step stability without NaNs. Also run gymnasium's env checker.

## 5. TRAINER (real learning, not a counter)

PPO on CPU with an actor-critic MLP, adaptive learning rate from a KL target, a learnable noise std, GAE, and an explicit entropy/clip configuration. Benchmark two designs on this machine and pick the faster one, with the numbers in the ADR: (a) Stable-Baselines3 PPO with a subprocess vector env; (b) a lean custom PPO in PyTorch where each worker process steps its own group of envs and sends rollouts through shared memory. Windows uses spawn, so avoid per-step pickling.
Requirements: seeded and reproducible config; checkpoint every N iterations; best-checkpoint tracking from the **separate evaluation worker** (fixed seeds, 20 episodes, 10 s, no noise, no pushes and one with pushes) run every K iterations; resume from checkpoint; clean stop and pause; worker crash recovery; metrics written as JSONL and into the experiments table (SQLite) so history survives restarts; all of these metrics available live: iteration, train time, policy steps, episode count, mean return/episode, mean episode length, falls %, push magnitude, steps/s, noise std, KL, learning rate, reward components, CPU %, RAM, workers ready. A metric that is not available shows "—".
Baseline: evaluate the untrained policy and a plain PD-hold controller before training, and compare every candidate against the best accepted policy using fixed evaluation seeds. A candidate is accepted only if the documented acceptance criteria are met.

## 6. THE STUDIO WINDOW

- New HUD nav item **ROBOTICS** (documented exception to the six-section rule, with ADR) containing the Studio, plus a **Pop out** button that opens the same Studio in its own browser window, so there is one dedicated window for training. A chat or voice command ("train the G1 to walk") creates the experiment and opens the Studio.
- **3D viewport**: three.js in the browser with the real G1 meshes (convert the Menagerie meshes to a browser-loadable format; keep the licence notice), floor grid, orbit/zoom/pan, shadows kept light for CPU/GPU load. It is driven by body poses or qpos streamed at 20-30 Hz over the authenticated WebSocket from a **dedicated preview worker**, separate from the training workers. Fallback if needed: offscreen MuJoCo frames as JPEG. Never replace this with a prerecorded animation.
- **Viewport mode label** (always visible, always truthful): `PD hold, no policy yet` / `LIVE PREVIEW: iteration N, deterministic policy` / `TRAIN ROLLOUT: one sampled env with exploration noise` / `REPLAY: recorded fall` or `REPLAY: recorded evaluation`. State clearly that only selected rollouts are rendered, not every training episode.
- **Falls are visible**: the FALLS counter, a "last falls" list, and a button to replay the trajectory of a recent fall (record qpos for the last N falls). A **Push** button applies a real impulse in the preview environment. Pause, step, reset, and speed controls on the preview.
- **Right panel and charts** as in section 1, fed only by real metrics, with the honest empty-state text until the first episodes end. Add a reward-component chart and an evaluation history table (policy version, success %, fall %, accepted/rejected).
- **Failure explanations**: after each evaluation, show rule-based diagnostics computed from logged data (time of fall, torso pitch/roll at fall, foot slip, which reward components dominated). Do not invent explanations. The local model may summarize these facts in words, and labels must say it is a summary.
- **Controls**: Start (opens an approval card), Pause, Resume, Stop, Cancel, Reset preview. The global kill switch and the OS hotkey must stop all robotics workers within a few seconds (tested).

## 7. JARVIS INTEGRATION AND BOUNDED AUTONOMY

- Starting a training job goes through the ConfirmationBroker as T2 with a preview: task, robot, algorithm, workers, expected CPU/RAM/disk, maximum steps, maximum wall-clock time, checkpoint retention, and the estimate from the throughput benchmark. Long jobs have a hard time and step budget.
- Natural-language intents: stand for N seconds, recover from a push, walk forward at a velocity, stop, resume, compare latest with best, explain recent failures. Convert each into an experiment config with measurable acceptance criteria written **before** training.
- Research assistant loop (bounded): after each evaluation round, JARVIS may propose a configuration change (reward weights, push-curriculum speed, learning-rate limits, command ramp) from a **schema-validated whitelist with min/max ranges**, record the hypothesis, apply it as a new experiment, evaluate against the baseline, and accept or reject it. It may NOT edit arbitrary Python code in this phase. Code changes go through the Code Lab view with diffs and my approval. Maximum iterations, maximum hours, and automatic stop on unrecoverable errors. Be honest in the UI that the 3B local model only suggests changes inside the whitelist.
- Experiments, evaluations, policies and failures persist in SQLite and survive restart. Add the experiments history view and a compare-two-experiments view.

## 8. ACCEPTANCE CRITERIA (write them into `robotics/benchmarks/*.json` before any long run)

- **Stand**: at least 95% of 50 evaluation episodes stay upright for 10 s, with torso tilt under a documented limit, no joint-limit violations above a documented rate, with and without a small push.
- **Push recovery**: documented push magnitudes, success rate on held-out seeds.
- **Walk forward**: velocity command 0.5 m/s (adjustable) for 10 s, at least 80% success, fall rate at most 10%, velocity tracking error under a documented threshold, over 50 held-out evaluation episodes.
Do not claim stand or walk until the corresponding benchmark has actually passed. A saved checkpoint is not proof.

## 9. TESTS AND REAL EVIDENCE

Unit and integration tests for the model, environment, trainer (2-iteration smoke run showing parameters and metrics change, checkpoint save and reload producing identical outputs), evaluation, resource guards (simulate low RAM and low disk), cancellation, worker crash, restart persistence, auth on every new route, and kill-switch stop. Vitest tests for the Studio components, Playwright tests at 1366x768 and 1920x1080 with screenshots saved to `docs\screenshots\robotics-r2-*`, axe 0 violations, and zero external network requests. Run a **real 3-minute training session** on this PC and capture screenshots of the Studio showing real numbers, plus the raw metrics file. Run `scripts\test.ps1` and the robotics test script and paste the raw output.

## 10. ORDER OF WORK (stop at each gate and wait for my approval)

- **R2.1 + R2.2 — Gate A**: G1 import with licence record and inspector report; the G1 shown in the browser viewport in PD-hold with the honest label; the environment and tests; the throughput benchmark and time estimates; resource guard rails. Report and stop.
- **R2.3 + R2.4 — Gate B**: the trainer with checkpoint/resume/evaluation/baseline, the complete Studio window wired to real metrics, approval card, kill switch, persistence, the 3-minute real session with screenshots. Report and stop.
- **R2.5**: only after I approve, a stand training run within the budget I set, then push recovery, then walking. These long runs happen at my request.

Do not start the Operator, Phase 7B, Phase 11, Phase 13 or any other phase. Do not touch real hardware.

## 11. FINAL REPORT FORMAT

Summary; files changed; how to run and verify; tests (real counts); evidence with file paths; not done and limitations; security and privacy notes; decisions and deviations; item-by-item checklist for sections 2-9 marked Done, Partial, or Not done; and the question "Approved to continue?".
