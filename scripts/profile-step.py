"""Profile individual components of G1Env step execution."""

from __future__ import annotations

import cProfile
import io
import pstats
import time

import numpy as np

from robotics.envs.g1_env import G1Env


def profile_components(n_steps: int = 500) -> None:
    env = G1Env()
    env.reset(seed=42)
    action = np.zeros(12, dtype=np.float32)

    # Warmup
    for _ in range(10):
        env.step(action)

    print(f"===========================================================")
    print(f"     G1Env STEP COMPONENT BREAKDOWN ({n_steps} policy steps)     ")
    print(f"===========================================================")

    t_physics_total = 0.0
    t_obs_total = 0.0
    t_reward_total = 0.0
    t_action_prep_total = 0.0
    t_other_total = 0.0

    t_start = time.perf_counter()
    for _ in range(n_steps):
        # 1. Action prep
        t0 = time.perf_counter()
        action_array = np.asarray(action, dtype=np.float64)
        clipped_action = np.clip(action_array, -1.0, 1.0)
        target_leg_positions = env.default_leg_qpos + clipped_action * env.config.action_scale
        target_leg_positions = np.clip(
            target_leg_positions,
            env.leg_joint_limits[:, 0],
            env.leg_joint_limits[:, 1],
        )
        env.data.ctrl[0:12] = target_leg_positions
        env.data.ctrl[12:29] = env.default_ctrl[12:29]
        t1 = time.perf_counter()
        t_action_prep_total += (t1 - t0)

        # 2. Physics stepping (decimation=10, mj_step x 10)
        t0 = time.perf_counter()
        for _ in range(env.config.decimation):
            import mujoco
            mujoco.mj_step(env.model, env.data)
        t1 = time.perf_counter()
        t_physics_total += (t1 - t0)

        # 3. Observation extraction
        t0 = time.perf_counter()
        obs = env._get_obs()
        t1 = time.perf_counter()
        t_obs_total += (t1 - t0)

        # 4. Reward calculation
        t0 = time.perf_counter()
        pelvis_height = float(env.data.qpos[2])
        root_quat = env.data.qpos[3:7]
        from robotics.envs.g1_env import quat_to_rpy
        roll, pitch, _ = quat_to_rpy(root_quat)
        rewards = env._compute_rewards(clipped_action, pelvis_height, roll, pitch, False)
        t1 = time.perf_counter()
        t_reward_total += (t1 - t0)

    total_time = time.perf_counter() - t_start

    print(f"Total Wall Time           : {total_time * 1000:.2f} ms ({total_time:.3f} s)")
    print(f"Mean Policy Step Time     : {total_time / n_steps * 1000:.3f} ms")
    print(f"Throughput (Single Env)   : {n_steps / total_time:.1f} steps/s\n")
    print(f"Component Breakdown per Step:")
    print(f"  - Physics (mj_step x 10): {t_physics_total / n_steps * 1000:.3f} ms ({t_physics_total / total_time * 100:.1f}%)")
    print(f"  - Action Processing     : {t_action_prep_total / n_steps * 1000:.3f} ms ({t_action_prep_total / total_time * 100:.1f}%)")
    print(f"  - Observation Extraction: {t_obs_total / n_steps * 1000:.3f} ms ({t_obs_total / total_time * 100:.1f}%)")
    print(f"  - Reward Computation    : {t_reward_total / n_steps * 1000:.3f} ms ({t_reward_total / total_time * 100:.1f}%)")
    print(f"  - Other / Overhead      : {(total_time - t_physics_total - t_action_prep_total - t_obs_total - t_reward_total) / n_steps * 1000:.3f} ms")

    # MuJoCo internal solver stats
    print(f"\nMuJoCo Solver & Contact Stats:")
    print(f"  - Active Contacts (ncon) : {env.data.ncon}")
    print(f"  - Constraints (nefc)     : {env.data.nefc}")
    print(f"  - Solver Iterations      : {env.data.solver_niter[0]}")
    print(f"  - Model Total Geoms      : {env.model.ngeom}")
    mesh_geoms = sum(1 for i in range(env.model.ngeom) if env.model.geom_type[i] == 7)  # mjGEOM_MESH = 7
    print(f"  - Mesh Geoms             : {mesh_geoms} / {env.model.ngeom}")

    # Standard cProfile for function calls
    print(f"\n===========================================================")
    print(f"                   DETAILED CPROFILE STATS                 ")
    print(f"===========================================================")
    pr = cProfile.Profile()
    env.reset(seed=42)
    pr.enable()
    for _ in range(n_steps):
        env.step(action)
    pr.disable()

    s = io.StringIO()
    ps = pstats.Stats(pr, stream=s).sort_stats("cumulative")
    ps.print_stats(25)
    print(s.getvalue())

    env.close()


if __name__ == "__main__":
    profile_components(500)
