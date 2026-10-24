# ROBOTICS R3 — SELF-TRAINING HUMANOID LAB (MASTER SPECIFICATION)

Read first: `AGENTS.md`, `docs/ROBOTICS_ARCHITECTURE.md`, `docs/SECURITY_REVIEW.md`, `JARVIS_TRAINING_STUDIO.md`, `docs/CAPABILITIES.md`, and the latest robotics evidence. All permanent rules apply: real functionality only, no fabricated metrics, animations, or success states; raw evidence saved with Tee-Object under `docs\evidence\robotics-r3-*`; every route authenticated and in the generated auth matrix; T2+ actions through the ConfirmationBroker; separate commits per cluster; honest Done / Partial / Not done labels; terminate only processes you started and tracked by PID; never print or persist secrets; project data outside OneDrive. **Simulation only. No hardware commands, ever.**

**Precondition (verify first, stop if false):** Gate A2 (performance, honesty, hygiene) is approved and the measured training throughput is recorded. If throughput is below the level needed for a task, say so and do only the clusters that are feasible.

## 0. WHAT I WANT

I give a plain command, in JARVIS chat or by voice ("teach the robot to hold a box"), or in Antigravity through a command-line tool, and the system actually runs the whole loop: understand the goal, build a task, train, watch it fail, diagnose, adjust within safe limits, retrain, evaluate against a baseline, keep the best, and report. I watch it continuously in one Studio window, in 3D, with real axes, zoom, and any camera angle, including the failures. I want the most advanced version of this that is real and testable on my PC, built in stages, with every feature honest about what it can and cannot do.

**Truth rules for this lab:** a training episode that fails is normal learning, not a bug; a saved checkpoint is not proof of a skill; a skill is "learned" only when its pre-written benchmark passes on held-out seeds; a replay is always labeled as a replay; estimates are labeled as estimates; unavailable metrics show "—".

## 1. ONE ORCHESTRATOR, THREE DOORS

Build a single **Experiment Orchestrator** (job queue, worker manager, experiment database, policy registry) with three entry points that all use the same code and the same approval rules:
1. **JARVIS chat/voice**: intents like "train stand", "teach the robot to hold a box", "why did the last runs fail", "compare latest to best", "pause training", "run overnight until 7 am".
2. **Antigravity/terminal CLI**: `python -m robotics.cli` (and `scripts\robo.ps1`) with commands: `plan "<goal>"`, `train <skill> --budget 2h --workers auto`, `status`, `watch` (opens the Studio), `pause`, `resume`, `stop`, `eval <policy>`, `compare <a> <b>`, `diagnose <experiment>`, `export <policy>`, `skills`, `models`. The CLI prints real data only and returns non-zero on failure, so an AI coding agent can run it.
3. **Studio UI** buttons.
**TaskSpec**: every natural-language goal is converted into a validated JSON TaskSpec (robot, skill, scene and objects, observation and action definition, reward components and weights from the vetted library, curriculum stages, success criteria, evaluation protocol, resource and time budget, stop conditions). I see and can edit the TaskSpec before it runs. Starting a job shows an approval card (T2) with workers, expected CPU/RAM/disk, maximum steps, maximum hours, and the throughput-based estimate. Ambiguous goals produce one short clarifying question.

## 2. THE LIVE STUDIO (ONE WINDOW, CONTINUOUS)

### 2.1 3D viewport (three.js in the browser; real G1 meshes with licence notice kept)
- **Continuous live preview**: a dedicated preview worker runs the latest policy nonstop, auto-resets on fall or timeout, and streams poses at 15-30 Hz over the authenticated WebSocket. It never steals CPU from training (lower priority, adjustable fps: off / 10 / 20 / 30).
- **Modes, always labeled truthfully**: `PD hold, no policy yet`, `LIVE: policy iteration N (deterministic)`, `TRAIN ROLLOUT: sampled env with exploration noise`, `GRID: 8 parallel training envs`, `REPLAY: recorded fall/evaluation`, `INTERACTIVE: manual debugging`. State plainly that only selected rollouts are rendered, not every training episode.
- **Axes and planes**: a world axes gizmo with X red, Y green, Z blue and labels, a labeled ground grid with meter ticks, optional XY/XZ/YZ reference planes, a scale ruler, and a coordinate readout of the robot's base position and orientation in the world frame. Toggle each.
- **Camera**: free orbit around any point on all three axes, zoom in/out, pan, preset views (front, back, left, right, top, bottom, isometric), follow-robot camera, fixed-world camera, smooth transitions, camera bookmarks, and a reset view. Mouse, touchpad and keyboard shortcuts. Egocentric head-camera picture-in-picture rendered from the robot's own camera frame (if the model has one; otherwise a documented virtual camera).
- **Playback**: pause, resume, single-step, slow motion (1/10, 1/4, 1/2, 1x), speed up, scrub through the last N seconds of the live buffer, loop a replay, record a replay to WebM/MP4 from the canvas, take screenshots.
- **Overlays** (toggle): contact points and contact force vectors, support polygon, center of mass and its ground projection, joint torque heatmap on the body, joint limit warnings, foot-contact indicators, velocity command arrow vs actual velocity arrow, trajectory trails, held-object attachment indicator, and a **fall marker** showing when, where and how the robot fell.
- **Grid of parallel robots**: a mode that renders 8-16 envs side by side so I can see many attempts at once (rendering cost configurable; fewer by default).
- **Interact**: poke the robot with the mouse (apply a force vector arrow and magnitude in the preview env), drag objects, spawn and delete objects, change friction or payload live in the preview only; none of this alters a running training job unless I create a new experiment.
- **Falls are never hidden**: a FALLS counter, a "recent falls" list with cause tags (fell forward/backward/sideways, early/late, foot slip, joint-limit hit, self-collision, dropped object), and one-click replay of any recent fall from recorded poses.

### 2.2 Dashboard (right panel and tabs; keep the UI-1 clean style)
Tabs inside the Studio: **LIVE**, **SCENE**, **EXPERIMENTS**, **SKILLS**, **CODE LAB**, **REPORTS**, **SETTINGS**.
- LIVE: status, workers ready x / N, the 3x3 stats grid (iteration, train time, policy steps, episode, falls, push, steps/s, noise std, KL / LR), config line, charts: return and episode length; falls % and push/curriculum level; per-reward-component stacked chart; success rate; policy entropy; value loss; explained variance; gradient norm; episode-length histogram; joint torque and velocity plots; contact force plots; CPU/RAM/disk. All from real logs; honest empty states.
- Failure explanations from real data after every evaluation (time of fall, body orientation, which reward components dominated, foot slip, which joints saturated), with failure clustering across many episodes ("62% of failures: backward fall within 1.2 s of a push"). A model-written summary is allowed only when labeled as a summary of those facts.
- EXPERIMENTS: persistent timeline (SQLite): TaskSpec, hypothesis, config diff, code hash, seeds, metrics, evaluation results, checkpoints, accepted/rejected with reason; overlay and compare any two experiments; export CSV/PNG/Markdown.
- REPORTS: auto-generated Markdown/HTML experiment reports with charts, video clips of the best and worst episodes, and the honest conclusion.

## 3. SKILL TREE (each skill has a written benchmark BEFORE training; no skill is claimed without passing)

Build the benchmark files in `robotics/benchmarks/` with thresholds chosen from the model's physics and documented.
1. **Stand** (10 s, with and without small pushes). 2. **Push recovery** (increasing impulses, held-out directions). 3. **Step in place**. 4. **Walk forward** at a commanded velocity. 5. **Stop, turn, velocity command tracking**. 6. **Robustness**: friction, mass, latency and sensor-noise randomization; slopes and rough ground using generated height fields; low steps. 7. **Carry/hold an object with both arms** (the G1 model has no finger joints, so "hold" means a bimanual hold or carry of a box or tray; progress through reach, contact, lift, hold standing, hold while stepping or walking). 8. **Single-arm reach and place** with a fixed or standing base. 9. **Dexterous grasping**: only with a separate model that really has hands (verify candidates in MuJoCo Menagerie, record licences); keep it a separate fixed-base arm-and-hand track, not the G1. 10. **Whole-body coordination** (arms and legs together). 11. **Imitation**: load permitted reference motions or my own demonstrations (recorded by teleoperation with keyboard or gamepad in the Studio) and train motion tracking or behavior cloning, then refine with RL. 12. **Navigation** to a target point in a simple scene using the walking policy as a low-level controller (hierarchical control).
For every skill, state honestly what is feasible on this CPU, what needs far more compute, and what depends on more data. Do not weaken thresholds to look successful.

## 4. TRAINING ENGINE (all real, all measured)

- PPO on CPU workers (pick the faster of SB3 and a lean custom implementation from your benchmarks), adaptive KL learning rate, learnable noise, GAE; vectorized in-worker envs; shared-memory buffers; reproducible seeds; checkpoint/resume; best-checkpoint tracking from a separate evaluation worker; baseline comparison on fixed and held-out seeds with confidence intervals; crash recovery.
- Advanced, each behind a config flag and measured by ablation (keep it only if it helps): automatic curriculum driven by success rate; push/perturbation curriculum; domain randomization; asymmetric actor-critic; observation history; left-right symmetry augmentation for locomotion; action smoothing and rate penalties; actuator and latency models; reward-hacking detector (flags when reward rises while success falls); plateau detection and early stopping; small population-based hyperparameter search within the budget; checkpoint tournament for choosing the best policy; optional behavior-cloning warm start from demonstrations.
- Reward library: vetted, documented, unit-tested reward and penalty components with weights and ranges. New components enter the library only through the Code Lab with tests and my approval.

## 5. SELF-TRAINING LOOP (bounded autonomy)

After each evaluation round the **research agent** may: read the logs, name the most likely cause from measured data, write a hypothesis, and propose a change from the **schema-validated whitelist** (reward weights, curriculum speed, push level, learning-rate limits, entropy, network size within bounds, observation history length, randomization ranges, choosing which stage to retrain). It applies the change as a new experiment, evaluates against the baseline, and accepts or rejects it. It may propose new reward components or code through the Code Lab: diff, tests, my approval. It may not edit arbitrary code, disable tests or guards, or raise its own limits.
Hard limits: maximum iterations, steps, wall-clock hours, no-progress rounds, and disk budget; automatic stop on instability (NaNs, divergence) with a clear report. **Overnight mode**: "train until 7 am" via the scheduler; prevent Windows sleep during the job only with my approval and restore afterwards; stop cleanly at the deadline; save a morning report that the 7B briefing can read. The local 3B model only explains and proposes inside the whitelist, and the UI says so; stronger models (Antigravity) are used for code changes in the Code Lab.

## 6. SCENES, MODELS, SENSORS

- **Scene editor**: floor types, friction patches, slopes, stairs, rough terrain generator, boxes/cylinders/spheres/trays with mass, size and friction, obstacle courses, moving or pushing disturbances, payloads. Scenes are saved as versioned files and referenced by the TaskSpec.
- **Robot library**: G1 first; add other legitimately licensed models from MuJoCo Menagerie only after verifying the file format, licence, assets and inspector report (for example other humanoids or legged robots). Provide an importer for my own MJCF/URDF with the inspector and clear errors. Never assume a policy transfers between robots.
- **Sensors**: IMU, joint encoders, foot force, optional simulated camera and depth image for later stages, with configurable noise and latency.

## 7. CODE LAB

Syntax-highlighted source of the environment, rewards and configs actually used; diff of every proposed change with the reason; test results attached to each change; which source hash produced which policy; accept/reject; rollback; label each file as executed, passed tests, failed tests, or proposal only. Generated code runs only in isolated worker processes in the robotics workspace. No arbitrary shell, no new dependencies without approval.

## 8. POLICY EXPORT AND DEPLOYMENT READINESS (documentation and tests only)

Export to ONNX where supported with a parity test against the original policy within a stated tolerance; record observation/action specs, joint order, limits, scaling, control frequency, checksums, benchmark results, known failure modes and licences in a policy card. Include a sim-to-real readiness checklist. No hardware connection, no motor commands.

## 9. COMPUTE AND SAFETY

Use measured throughput to give honest time estimates per skill. Keep CPU training default with 2 reserved cores, low priority, RAM and disk guards, retention policy, and the global kill switch plus OS hotkey stopping all robotics workers within seconds (tested). Make the task and environment definitions framework-neutral so the same TaskSpec can later be run on a rented GPU with a GPU-capable framework, but never upload anything without my explicit approval and never create paid resources on your own.

## 10. ORDER OF WORK (stop at every gate and wait for my approval)

- **R3.1 Viewer v2**: three.js viewer with axes, planes, camera presets, overlays, grid mode, continuous preview, fall markers and replays, tested with the untrained PD-hold and a scripted real perturbation. Gate.
- **R3.2 Trainer + Studio wiring** (the old Gate B): PPO, evaluation worker, baseline, checkpoints, live metrics, approval card, kill switch, persistence, a real 3-minute training session with screenshots. Gate.
- **R3.3 Stand and push recovery** with benchmarks written first. A real run within the budget I set. Gate.
- **R3.4 Orchestrator, TaskSpec, CLI and chat/voice intents**, experiments database and compare views. Gate.
- **R3.5 Self-training loop and overnight mode**, failure clustering and reports. Gate.
- **R3.6 Walking, turning, velocity tracking**; then robustness and terrain. Each with benchmarks. Gates.
- **R3.7 Hold/carry a box with both arms**, then reach-and-place. Gates.
- **R3.8 Scene editor, robot library, Code Lab, imitation and teleoperation demos, hierarchical navigation, ONNX export.** Gates.
- **R3.9 (optional, only on my approval)** a separate dexterous-hand grasping track or a rented-GPU backend.

For every cluster: plan with risks first, implement, tests, raw evidence, Playwright screenshots at 1366x768 and 1920x1080, axe 0 violations, zero external requests from the browser, `scripts\test.ps1` raw output, item-by-item checklist, and the question "Approved to continue?". Do not start any non-robotics phase.
