"""Test G1 standing stability at dt=0.005s and decimation=4 with external pushes."""

from __future__ import annotations

import math
import numpy as np

from robotics.envs.g1_env import G1Env, G1EnvConfig


def test_stability() -> dict[str, float | bool | str]:
    cfg = G1EnvConfig(physics_dt=0.005, decimation=4, max_episode_steps=500)
    env = G1Env(config=cfg)
    obs, info = env.reset(seed=42)

    action = np.zeros(12, dtype=np.float32)

    heights: list[float] = []
    tilts: list[float] = []
    has_nan_or_inf = False
    terminated_early = False
    failure_reason = ""

    # 500 steps x 0.02s = 10.0 seconds
    for step in range(500):
        # Apply pushes at 2.0s, 5.0s, 7.5s (step 100, 250, 375)
        if step == 100:
            env.apply_push_impulse(0.5, direction_rad=0.0)  # +X push
        elif step == 250:
            env.apply_push_impulse(0.5, direction_rad=math.pi / 2)  # +Y push
        elif step == 375:
            env.apply_push_impulse(0.5, direction_rad=math.pi)  # -X push

        obs, reward, terminated, truncated, info = env.step(action)

        h = float(info["pelvis_height"])
        roll_deg = abs(float(info["roll_deg"]))
        pitch_deg = abs(float(info["pitch_deg"]))
        tilt_deg = math.sqrt(roll_deg**2 + pitch_deg**2)

        heights.append(h)
        tilts.append(tilt_deg)

        if np.isnan(obs).any() or np.isinf(obs).any() or np.isnan(reward):
            has_nan_or_inf = True
            failure_reason = f"NaN/Inf detected at step {step}"
            break

        if terminated:
            terminated_early = True
            failure_reason = f"Fell at step {step} (h={h:.3f}m, tilt={tilt_deg:.1f}deg)"
            break

    env.close()

    mean_h = float(np.mean(heights)) if heights else 0.0
    std_h = float(np.std(heights)) if heights else 0.0
    max_tilt = float(np.max(tilts)) if tilts else 0.0

    is_stable = not has_nan_or_inf and not terminated_early and std_h < 0.05

    result = {
        "stable": is_stable,
        "steps_completed": len(heights),
        "total_sim_time_s": len(heights) * 0.02,
        "mean_height_m": round(mean_h, 4),
        "std_height_m": round(std_h, 4),
        "max_tilt_deg": round(max_tilt, 2),
        "has_nan_or_inf": has_nan_or_inf,
        "terminated_early": terminated_early,
        "failure_reason": failure_reason,
    }
    print("=== G1 STANDING STABILITY TEST (dt=0.005s, decimation=4, 50 Hz policy) ===")
    for k, v in result.items():
        print(f"  {k:<20}: {v}")
    return result


if __name__ == "__main__":
    test_stability()
