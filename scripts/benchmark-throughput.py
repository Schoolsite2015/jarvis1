"""Throughput benchmark for Unitree G1 environment across multi-worker configurations."""

from __future__ import annotations

import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

# Add project root to path
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from robotics.envs.g1_env import G1Env, G1EnvConfig
from robotics.guards.resource_guard import ResourceGuard, get_system_free_ram_gb


def _worker_benchmark_task(steps_per_worker: int, num_sub_envs: int, queue: mp.Queue) -> None:
    """Worker process: steps num_sub_envs G1 environments for steps_per_worker iterations."""
    envs = [G1Env() for _ in range(num_sub_envs)]
    for e in envs:
        e.reset()

    import numpy as np

    action = np.zeros(12, dtype=np.float32)

    start_t = time.perf_counter()
    for _ in range(steps_per_worker):
        for e in envs:
            e.step(action)
    elapsed = time.perf_counter() - start_t

    for e in envs:
        e.close()

    total_steps = steps_per_worker * num_sub_envs
    queue.put({"total_steps": total_steps, "elapsed": elapsed})


def run_benchmark_for_config(num_workers: int, num_sub_envs: int = 1, steps_per_worker: int = 100) -> dict[str, float]:
    """Run parallel benchmark for a specific worker and env configuration."""
    ram_before = get_system_free_ram_gb()
    queue: mp.Queue = mp.Queue()
    processes: list[mp.Process] = []

    start_wall = time.perf_counter()

    for _ in range(num_workers):
        p = mp.Process(
            target=_worker_benchmark_task,
            args=(steps_per_worker, num_sub_envs, queue),
        )
        p.start()
        processes.append(p)

    for p in processes:
        p.join()

    wall_elapsed = time.perf_counter() - start_wall
    ram_after = get_system_free_ram_gb()
    ram_delta_mb = max(0.0, (ram_before - ram_after) * 1024.0)

    total_steps_executed = 0
    while not queue.empty():
        item = queue.get()
        total_steps_executed += item["total_steps"]

    steps_per_sec = total_steps_executed / wall_elapsed if wall_elapsed > 0 else 0.0
    ram_per_worker_mb = (ram_delta_mb / num_workers) if num_workers > 0 else 0.0

    return {
        "workers": num_workers,
        "envs_per_worker": num_sub_envs,
        "total_envs": num_workers * num_sub_envs,
        "total_steps": total_steps_executed,
        "wall_time_s": wall_elapsed,
        "steps_per_sec": steps_per_sec,
        "ram_delta_mb": ram_delta_mb,
        "ram_per_worker_mb": ram_per_worker_mb,
    }


def main() -> None:
    guard = ResourceGuard()
    max_workers_allowed = guard.get_max_allowed_workers()
    free_ram = get_system_free_ram_gb()

    print("=========================================================")
    print("      JARVIS UNITREE G1 THROUGHPUT BENCHMARK (CPU)       ")
    print("=========================================================")
    print(f"Host CPU: Intel Core i5-12400F (6C / 12T)")
    print(f"Available Free RAM: {free_ram:.2f} GB")
    print(f"Guard Cap: Max {max_workers_allowed} workers (reserving 2 cores for OS/HUD)")
    print("---------------------------------------------------------")
    print(f"{'Workers':<8} | {'Envs':<6} | {'Total Envs':<10} | {'Steps/s':<10} | {'Time (s)':<8} | {'RAM/wrk (MB)':<12}")
    print("---------------------------------------------------------")

    worker_candidates = [1, 2, 4, 6, 8, 10]
    results = []

    for w in worker_candidates:
        if w > max_workers_allowed:
            print(f"{w:<8} | SKIPPED (exceeds guard limit of {max_workers_allowed} workers)")
            continue

        res = run_benchmark_for_config(num_workers=w, num_sub_envs=1, steps_per_worker=100)
        results.append(res)
        print(
            f"{res['workers']:<8} | "
            f"{res['envs_per_worker']:<6} | "
            f"{res['total_envs']:<10} | "
            f"{res['steps_per_sec']:<10.1f} | "
            f"{res['wall_time_s']:<8.2f} | "
            f"{res['ram_per_worker_mb']:<12.1f}"
        )

    # Find optimal throughput
    best = max(results, key=lambda x: x["steps_per_sec"])
    optimal_workers = int(best["workers"])
    peak_throughput = best["steps_per_sec"]

    print("---------------------------------------------------------")
    print(f"\n[RECOMMENDATION] Optimal default worker count: {optimal_workers} workers")
    print(f"[THROUGHPUT] Peak measured throughput: {peak_throughput:.1f} policy steps/sec (50 Hz control)")

    # Time estimates
    # Task 1: Stand (target 600,000 steps)
    stand_target_steps = 600_000
    stand_time_sec = stand_target_steps / peak_throughput
    stand_time_min = stand_time_sec / 60.0

    # Task 2: Walk (target 2,500,000 steps)
    walk_target_steps = 2_500_000
    walk_time_sec = walk_target_steps / peak_throughput
    walk_time_hours = walk_time_sec / 3600.0

    print("\n=== DERIVED TRAINING TIME ESTIMATES (CPU-ONLY) ===")
    print(f"1. Task 'Stand' (10s upright, push recovery):")
    print(f"   - Target steps: {stand_target_steps:,} policy steps")
    print(f"   - Estimated time: {stand_time_min:.1f} minutes ({stand_time_sec:.0f} seconds)")
    print(f"   - Assumptions: {optimal_workers} workers, PPO MLP policy, 50 Hz control rate, decimation 10.")
    print()
    print(f"2. Task 'Walk Forward' (0.5 m/s velocity tracking):")
    print(f"   - Target steps: {walk_target_steps:,} policy steps")
    print(f"   - Estimated time: {walk_time_hours:.1f} hours ({walk_time_sec/60:.1f} minutes)")
    print(f"   - Assumptions: {optimal_workers} workers, PPO with curriculum learning, CPU-only.")
    print(f"   - Note: Labeled strictly as estimate. Walking will NOT train instantaneously on CPU.")


if __name__ == "__main__":
    mp.freeze_support()
    main()
