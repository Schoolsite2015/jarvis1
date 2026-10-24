"""Reinforcement learning training script for Unitree G1 acrobatic backflip.

Trains a PPO policy on G1BackflipEnv, exports TorchScript weights,
and evaluates full dynamic rotation and landing performance.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

import gymnasium as gym
import numpy as np
import torch
import torch.nn as nn
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecMonitor

# Ensure repository root is on sys.path
ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from robotics.envs.g1_backflip_env import G1BackflipConfig, G1BackflipEnv


class BackflipMetricsCallback(BaseCallback):
    """Callback tracking peak apex height, rotation, and completion during training."""

    def __init__(self, verbose: int = 0) -> None:
        super().__init__(verbose)
        self.best_rotation_deg = 0.0
        self.best_apex_m = 0.0
        self.flips_achieved = 0

    def _on_step(self) -> bool:
        infos = self.locals.get("infos", [])
        for inf in infos:
            deg = inf.get("total_pitch_deg", 0.0)
            apex = inf.get("apex_height", 0.0)
            if abs(deg) > abs(self.best_rotation_deg):
                self.best_rotation_deg = deg
            if apex > self.best_apex_m:
                self.best_apex_m = apex
            if inf.get("flip_completed", False):
                self.flips_achieved += 1
        return True


class PolicyWrapper(nn.Module):
    """Clean inference wrapper for exporting TorchScript model without SB3 dependencies."""

    def __init__(self, policy: Any) -> None:
        super().__init__()
        self.mlp_extractor = policy.mlp_extractor
        self.action_net = policy.action_net

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        latent_pi, _ = self.mlp_extractor(obs)
        mean_actions = self.action_net(latent_pi)
        return torch.clamp(mean_actions, -1.0, 1.0)


def make_env_fn(seed: int, randomize: bool = True):
    def _init():
        cfg = G1BackflipConfig(
            randomize_friction=randomize,
            randomize_mass=randomize,
        )
        env = G1BackflipEnv(config=cfg)
        env.reset(seed=seed)
        return env
    return _init


def export_torchscript(model: PPO, export_path: Path, obs_dim: int = 55) -> Path:
    """Export trained PyTorch policy to standalone TorchScript (.pt) model."""
    export_path.parent.mkdir(parents=True, exist_ok=True)
    wrapper = PolicyWrapper(model.policy)
    wrapper.eval()

    dummy_input = torch.zeros(1, obs_dim, dtype=torch.float32)
    with torch.no_grad():
        traced_model = torch.jit.trace(wrapper, dummy_input)
        traced_model.save(str(export_path))

    return export_path


def evaluate_policy(env: G1BackflipEnv, model: PPO, num_episodes: int = 3) -> dict[str, Any]:
    """Run deterministic evaluation episodes and report physical metrics."""
    rotations = []
    apexes = []
    completions = []
    rewards = []

    for ep in range(num_episodes):
        obs, info = env.reset(seed=1000 + ep)
        ep_reward = 0.0
        while True:
            action, _ = model.predict(obs, deterministic=True)
            obs, reward, terminated, truncated, info = env.step(action)
            ep_reward += reward
            if terminated or truncated:
                break
        rotations.append(info["total_pitch_deg"])
        apexes.append(info["apex_height"])
        completions.append(info["flip_completed"])
        rewards.append(ep_reward)

    return {
        "mean_reward": float(np.mean(rewards)),
        "mean_rotation_deg": float(np.mean(rotations)),
        "max_apex_m": float(np.max(apexes)),
        "completion_rate": float(np.mean(completions)),
    }


def train(
    timesteps: int = 50000,
    num_envs: int = 4,
    export_dir: Path | None = None,
) -> tuple[PPO, dict[str, Any]]:
    """Execute PPO training run on G1 Backflip environment."""
    if export_dir is None:
        export_dir = ROOT / "models" / "policies" / "g1_backflip"
    export_dir.mkdir(parents=True, exist_ok=True)

    print("================================================================================")
    print("           UNITREE G1 DYNAMIC BACKFLIP RL TRAINING (SB3 PPO)                    ")
    print("================================================================================")
    print(f"Target Timesteps   : {timesteps}")
    print(f"Parallel Envs      : {num_envs}")
    print(f"Export Directory   : {export_dir}")
    print(f"Hardware Compute   : CPU (PyTorch {torch.__version__})")

    # Vectorized Environments
    env_fns = [make_env_fn(seed=100 + i, randomize=True) for i in range(num_envs)]
    vec_env = VecMonitor(DummyVecEnv(env_fns))

    # PPO Architecture for Continuous Control
    policy_kwargs = dict(
        net_arch=dict(pi=[256, 256], vf=[256, 256]),
        activation_fn=nn.Tanh,
    )

    model = PPO(
        "MlpPolicy",
        vec_env,
        learning_rate=3e-4,
        n_steps=512,
        batch_size=64,
        n_epochs=5,
        gamma=0.99,
        gae_lambda=0.95,
        clip_range=0.2,
        ent_coef=0.005,
        policy_kwargs=policy_kwargs,
        verbose=1,
    )

    metrics_cb = BackflipMetricsCallback()

    t0 = time.perf_counter()
    model.learn(total_timesteps=timesteps, callback=metrics_cb)
    train_time = time.perf_counter() - t0

    # Save SB3 Model
    sb3_model_path = export_dir / "g1_backflip_sb3.zip"
    model.save(str(sb3_model_path))

    # Export TorchScript standalone artifact
    ts_export_path = export_dir / "g1_backflip_policy.pt"
    export_torchscript(model, ts_export_path, obs_dim=55)

    print("\nTraining Finished Successfully!")
    print(f"Total Training Time: {train_time:.2f} s ({timesteps / train_time:.1f} steps/s)")
    print(f"SB3 Model Saved To : {sb3_model_path}")
    print(f"TorchScript Saved To: {ts_export_path}")

    # Evaluation
    eval_env = G1BackflipEnv(config=G1BackflipConfig(randomize_friction=False, randomize_mass=False))
    eval_metrics = evaluate_policy(eval_env, model, num_episodes=5)
    print(f"Evaluation Metrics : {eval_metrics}")

    return model, eval_metrics


def main():
    parser = argparse.ArgumentParser(description="Train Unitree G1 Backflip Policy")
    parser.add_argument("--timesteps", type=int, default=30000, help="Training timesteps")
    parser.add_argument("--num-envs", type=int, default=4, help="Parallel environments")
    parser.add_argument("--export-dir", type=str, default="", help="Directory for exported models")
    args = parser.parse_args()

    exp_dir = Path(args.export_dir) if args.export_dir else ROOT / "models" / "policies" / "g1_backflip"
    train(timesteps=args.timesteps, num_envs=args.num_envs, export_dir=exp_dir)


if __name__ == "__main__":
    main()
