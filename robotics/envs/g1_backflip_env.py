"""High-fidelity Gymnasium environment for Unitree G1 acrobatic backflip training.

Implements residual reinforcement learning on top of a 4-phase reference trajectory:
- Phase 0: Stand & Preparation (t in [0.0, 0.20]s)
- Phase 1: Deep Crouch & Spring Loading (t in [0.20, 0.45]s)
- Phase 2: Explosive Jump & Angular Impulse (t in [0.45, 0.60]s)
- Phase 3: Aerial Knee Tuck & Fast Rotation (t in [0.60, 1.05]s)
- Phase 4: Touchdown Extension & Compliant Landing (t in [1.05, 1.40]s)

Features:
- Residual action space on 12 leg joints and 2 pitch shoulders (14 actuated DoFs).
- Strict Unitree G1 hardware joint limits and torque saturation bounds.
- Sim-to-real domain randomization (friction, base mass, action latency).
- Phase-conditioned reward formulation for full 360-degree pitch rotation and upright landing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, ClassVar

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

from robotics.models.loader import ModelLoader


def quat_to_euler(q: np.ndarray) -> tuple[float, float, float]:
    """Convert quaternion [w, x, y, z] to roll, pitch, yaw in radians."""
    w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr_cosp, cosr_cosp)

    sinp = 2.0 * (w * y - z * x)
    pitch = math.asin(np.clip(sinp, -1.0, 1.0))

    siny_cosp = 2.0 * (w * z + x * y)
    cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny_cosp, cosy_cosp)
    return roll, pitch, yaw


@dataclass
class G1BackflipConfig:
    """Configuration for G1 Backflip environment."""

    physics_dt: float = 0.002  # 500 Hz simulation
    decimation: int = 10       # 50 Hz control loop (0.02s per step)
    max_duration_s: float = 1.40
    action_scale: float = 0.35  # Max residual joint offset in radians

    # Phase timing (seconds)
    t_crouch: float = 0.20
    t_jump: float = 0.45
    t_tuck: float = 0.60
    t_land: float = 1.05
    t_end: float = 1.40

    # Sim-to-Real Domain Randomization
    randomize_friction: bool = True
    friction_range: tuple[float, float] = (0.6, 1.2)
    randomize_mass: bool = True
    mass_perturb_range: tuple[float, float] = (-1.5, 1.5)  # kg
    action_latency_steps: int = 1  # 20 ms delay

    # Reward Weights
    weight_rotation_progress: float = 8.0
    weight_full_flip_bonus: float = 15.0
    weight_apex_height: float = 5.0
    weight_landing_upright: float = 10.0
    weight_landing_height: float = 6.0
    weight_landing_velocity: float = -2.0
    weight_torque_effort: float = -0.0005
    weight_action_rate: float = -0.01
    weight_head_collision: float = -25.0


class G1BackflipEnv(gym.Env):
    """Gymnasium environment for G1 Humanoid Dynamic Backflip."""

    metadata: ClassVar[dict[str, Any]] = {"render_modes": ["rgb_array"], "render_fps": 50}

    def __init__(
        self,
        config: G1BackflipConfig | None = None,
        model_identifier: str = "unitree_g1",
        render_mode: str | None = None,
        model: mujoco.MjModel | None = None,
        model_info: Any = None,
    ) -> None:
        super().__init__()
        self.config = config or G1BackflipConfig()
        self.render_mode = render_mode

        if model is not None:
            self.model = model
            self.model_info = model_info
        else:
            loader = ModelLoader()
            self.model, self.model_info = loader.load(model_identifier)
        self.data = mujoco.MjData(self.model)

        # Control rate
        self.dt = self.config.physics_dt * self.config.decimation
        self.max_steps = int(self.config.max_duration_s / self.dt)

        # Driven joints: 12 leg joints + 2 shoulder pitch joints (indices: 0..11 and 15, 22)
        # Actuators:
        #  0..5: Left Leg (hip pitch, roll, yaw, knee, ankle pitch, roll)
        #  6..11: Right Leg (hip pitch, roll, yaw, knee, ankle pitch, roll)
        #  15: Left Shoulder Pitch
        #  22: Right Shoulder Pitch
        self.driven_actuators = list(range(12)) + [15, 22]
        self.num_actions = len(self.driven_actuators)  # 14 DoFs

        # Base nominal standing posture
        if self.model.nkey > 0:
            mujoco.mj_resetDataKeyframe(self.model, self.data, 0)
        mujoco.mj_forward(self.model, self.data)

        self.nominal_ctrl = np.copy(self.data.ctrl)
        self.default_qpos = np.copy(self.data.qpos)

        # Cache reference keyframe postures for 4 phases (29 DoFs)
        self._init_phase_postures()

        # Action Space: [-1, 1] residual offsets on 14 DoFs
        self.action_space = spaces.Box(
            low=-1.0,
            high=1.0,
            shape=(self.num_actions,),
            dtype=np.float32,
        )

        # Observation Space:
        #  3 (base gyro angular velocity)
        #  3 (projected gravity in base frame)
        #  3 (base linear velocity in base frame)
        #  1 (base height Z)
        #  2 (phase clock: sin(2pi*phi), cos(2pi*phi))
        #  14 (current joint positions relative to reference)
        #  14 (joint velocities)
        #  14 (previous actions)
        #  1 (accumulated pitch rotation in rad)
        #  Total = 3 + 3 + 3 + 1 + 2 + 14 + 14 + 14 + 1 = 55
        self.obs_dim = 55
        self.observation_space = spaces.Box(
            low=-np.inf,
            high=np.inf,
            shape=(self.obs_dim,),
            dtype=np.float32,
        )

        # Action latency buffer
        self._action_buffer: list[np.ndarray] = []
        self.prev_action = np.zeros(self.num_actions, dtype=np.float32)
        self.step_count = 0
        self.total_pitch_rad = 0.0
        self.max_apex_z = 0.0
        self.flip_completed = False

    def _init_phase_postures(self) -> None:
        """Pre-calculate keyframe postures for the 4 backflip phases."""
        self.pose_stand = np.copy(self.nominal_ctrl)

        # Phase 1: Deep crouch
        self.pose_crouch = np.copy(self.nominal_ctrl)
        self.pose_crouch[0] = -0.95   # L hip pitch
        self.pose_crouch[6] = -0.95   # R hip pitch
        self.pose_crouch[3] = 1.70    # L knee deep bend
        self.pose_crouch[9] = 1.70    # R knee deep bend
        self.pose_crouch[4] = -0.75   # L ankle dorsiflex
        self.pose_crouch[10] = -0.75  # R ankle dorsiflex
        self.pose_crouch[15] = 1.80   # L shoulder swing back
        self.pose_crouch[22] = 1.80   # R shoulder swing back

        # Phase 2: Explosive jump (full vertical thrust + rearward angular impulse)
        self.pose_jump = np.copy(self.nominal_ctrl)
        self.pose_jump[0] = 0.85     # Hips push back
        self.pose_jump[6] = 0.85
        self.pose_jump[3] = 0.05     # Knees snap extend
        self.pose_jump[9] = 0.05
        self.pose_jump[4] = 0.50     # Ankles plantarflex push
        self.pose_jump[10] = 0.50
        self.pose_jump[14] = -0.30   # Waist arch
        self.pose_jump[15] = -2.50   # Shoulders whip overhead
        self.pose_jump[22] = -2.50

        # Phase 3: Aerial tuck (compact moment of inertia to accelerate pitch rotation)
        self.pose_tuck = np.copy(self.nominal_ctrl)
        self.pose_tuck[0] = -2.10    # Hips flex tight to chest
        self.pose_tuck[6] = -2.10
        self.pose_tuck[3] = 2.45     # Knees flex tight
        self.pose_tuck[9] = 2.45
        self.pose_tuck[4] = 0.0
        self.pose_tuck[10] = 0.0
        self.pose_tuck[14] = 0.40    # Waist crunch
        self.pose_tuck[15] = -0.80
        self.pose_tuck[22] = -0.80
        self.pose_tuck[18] = 1.80
        self.pose_tuck[25] = 1.80

        # Phase 4: Landing posture
        self.pose_land = np.copy(self.nominal_ctrl)
        self.pose_land[0] = -0.35    # Hips prepare to absorb
        self.pose_land[6] = -0.35
        self.pose_land[3] = 0.80     # Knees flexed ready to damp
        self.pose_land[9] = 0.80
        self.pose_land[4] = -0.30
        self.pose_land[10] = -0.30

    def get_reference_pose(self, t: float) -> np.ndarray:
        """Interpolate nominal trajectory reference pose for time t."""
        cfg = self.config
        if t < cfg.t_crouch:
            return self.pose_stand
        elif t < cfg.t_jump:
            alpha = (t - cfg.t_crouch) / (cfg.t_jump - cfg.t_crouch)
            return (1.0 - alpha) * self.pose_stand + alpha * self.pose_crouch
        elif t < cfg.t_tuck:
            alpha = (t - cfg.t_jump) / (cfg.t_tuck - cfg.t_jump)
            return (1.0 - alpha) * self.pose_crouch + alpha * self.pose_jump
        elif t < cfg.t_land:
            alpha = min(1.0, (t - cfg.t_tuck) / 0.12)
            return (1.0 - alpha) * self.pose_jump + alpha * self.pose_tuck
        else:
            alpha = min(1.0, (t - cfg.t_land) / 0.15)
            return (1.0 - alpha) * self.pose_tuck + alpha * self.pose_land

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        super().reset(seed=seed)

        # Reset MuJoCo physics to standing keyframe
        if self.model.nkey > 0:
            mujoco.mj_resetDataKeyframe(self.model, self.data, 0)
        else:
            mujoco.mj_resetData(self.model, self.data)

        # Sim-to-Real domain randomization
        if self.config.randomize_friction and self.np_random is not None:
            fric = self.np_random.uniform(*self.config.friction_range)
            self.model.geom_friction[:, 0] = fric

        if self.config.randomize_mass and self.np_random is not None:
            delta_m = self.np_random.uniform(*self.config.mass_perturb_range)
            self.model.body_mass[1] = max(1.0, 3.813 + delta_m)

        mujoco.mj_forward(self.model, self.data)

        self.step_count = 0
        self.total_pitch_rad = 0.0
        self.max_apex_z = float(self.data.qpos[2])
        self.flip_completed = False
        self.prev_action = np.zeros(self.num_actions, dtype=np.float32)
        self._action_buffer = [np.zeros(self.num_actions, dtype=np.float32) for _ in range(self.config.action_latency_steps + 1)]

        obs = self._get_obs(t=0.0)
        info: dict[str, Any] = {"phase": "STAND", "total_pitch_deg": 0.0, "apex_height": self.max_apex_z}
        return obs, info

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        self.step_count += 1
        t = self.step_count * self.dt
        phi = min(1.0, t / self.config.max_duration_s)

        # Sim-to-real latency queue
        self._action_buffer.append(np.asarray(action, dtype=np.float32))
        effective_action = self._action_buffer.pop(0)

        # Reference trajectory + policy residual action
        ref_ctrl = self.get_reference_pose(t)
        target_ctrl = np.copy(ref_ctrl)

        for idx, act_id in enumerate(self.driven_actuators):
            residual = float(effective_action[idx]) * self.config.action_scale
            # Apply joint limits
            low = self.model.actuator_ctrlrange[act_id, 0]
            high = self.model.actuator_ctrlrange[act_id, 1]
            target_ctrl[act_id] = np.clip(ref_ctrl[act_id] + residual, low, high)

        self.data.ctrl[:] = target_ctrl

        # Advance physics at 500 Hz across decimation steps
        for _ in range(self.config.decimation):
            mujoco.mj_step(self.model, self.data)
            pitch_rate = float(self.data.qvel[4])  # root pitch velocity
            self.total_pitch_rad += pitch_rate * self.config.physics_dt

        z = float(self.data.qpos[2])
        if z > self.max_apex_z:
            self.max_apex_z = z

        target_pitch_rad = -2.0 * math.pi
        if self.total_pitch_rad <= target_pitch_rad and not self.flip_completed:
            self.flip_completed = True

        # Compute rewards
        reward, reward_breakdown = self._compute_reward(t, effective_action)

        # Termination checks
        terminated = False
        truncated = self.step_count >= self.max_steps

        # Catastrophic head collision penalty
        head_z = float(self.data.xpos[mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "head")][2]) if mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "head") >= 0 else z
        if t > 0.40 and head_z < 0.20:
            # Head slammed into floor
            reward += self.config.weight_head_collision
            terminated = True

        obs = self._get_obs(t=t)
        self.prev_action = np.copy(effective_action)

        info = {
            "phase": self._get_phase_name(t),
            "total_pitch_deg": math.degrees(self.total_pitch_rad),
            "apex_height": self.max_apex_z,
            "flip_completed": self.flip_completed,
            "reward_breakdown": reward_breakdown,
        }
        return obs, reward, terminated, truncated, info

    def _compute_reward(self, t: float, action: np.ndarray) -> tuple[float, dict[str, float]]:
        cfg = self.config
        rewards = {}

        # 1. Rotation Progress Reward: incentive to rotate towards -360 deg
        target_pitch = -2.0 * math.pi
        rot_progress = min(1.0, max(0.0, -self.total_pitch_rad / (2.0 * math.pi)))
        rewards["rotation_progress"] = float(cfg.weight_rotation_progress * rot_progress)

        # 2. Completion bonus once full 360 rotation is achieved
        rewards["flip_completed"] = float(cfg.weight_full_flip_bonus if self.flip_completed else 0.0)

        # 3. Apex clearance reward: Encourage explosive jump
        apex_error = max(0.0, 1.15 - self.max_apex_z)
        rewards["apex_height"] = float(cfg.weight_apex_height * math.exp(-3.0 * apex_error))

        # 4. Landing stability reward (active during Phase 4)
        if t >= cfg.t_land:
            roll, pitch, _ = quat_to_euler(self.data.qpos[3:7])
            tilt = math.sqrt(roll * roll + pitch * pitch)
            rewards["landing_upright"] = float(cfg.weight_landing_upright * math.exp(-4.0 * tilt))

            z_err = abs(float(self.data.qpos[2]) - 0.79)
            rewards["landing_height"] = float(cfg.weight_landing_height * math.exp(-5.0 * z_err))

            linvel = float(np.linalg.norm(self.data.qvel[0:3]))
            rewards["landing_velocity"] = float(cfg.weight_landing_velocity * linvel)
        else:
            rewards["landing_upright"] = 0.0
            rewards["landing_height"] = 0.0
            rewards["landing_velocity"] = 0.0

        # Regularization penalties
        rewards["torque_effort"] = float(cfg.weight_torque_effort * float(np.sum(np.square(self.data.qfrc_actuator))))
        rewards["action_rate"] = float(cfg.weight_action_rate * float(np.sum(np.square(action - self.prev_action))))

        total = sum(rewards.values())
        return total, rewards

    def _get_phase_name(self, t: float) -> str:
        cfg = self.config
        if t < cfg.t_crouch:
            return "STAND"
        elif t < cfg.t_jump:
            return "CROUCH"
        elif t < cfg.t_tuck:
            return "EXPLOSIVE_JUMP"
        elif t < cfg.t_land:
            return "AERIAL_TUCK"
        else:
            return "LANDING"

    def _get_obs(self, t: float) -> np.ndarray:
        phi = min(1.0, t / self.config.max_duration_s)
        phase_clock = np.array([math.sin(2.0 * math.pi * phi), math.cos(2.0 * math.pi * phi)], dtype=np.float32)

        # Base angular velocity (gyro)
        gyro = np.asarray(self.data.qvel[3:6], dtype=np.float32)

        # Projected gravity in base frame
        q = self.data.qpos[3:7]
        w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
        # R_inv * [0, 0, -1]
        gx = 2.0 * (x * z - w * y)
        gy = 2.0 * (y * z + w * x)
        gz = -(w * w - x * x - y * y + z * z)
        proj_gravity = np.array([gx, gy, gz], dtype=np.float32)

        # Base linear velocity
        linvel = np.asarray(self.data.qvel[0:3], dtype=np.float32)
        base_z = np.array([float(self.data.qpos[2])], dtype=np.float32)

        # Joint positions relative to nominal reference
        ref_ctrl = self.get_reference_pose(t)
        joint_pos_rel = np.zeros(self.num_actions, dtype=np.float32)
        joint_vel = np.zeros(self.num_actions, dtype=np.float32)
        for i, act_id in enumerate(self.driven_actuators):
            joint_pos_rel[i] = float(self.data.qpos[7 + act_id] - ref_ctrl[act_id])
            joint_vel[i] = float(self.data.qvel[6 + act_id])

        rot_rad = np.array([float(self.total_pitch_rad)], dtype=np.float32)

        obs = np.concatenate(
            [
                gyro,             # 3
                proj_gravity,     # 3
                linvel,           # 3
                base_z,           # 1
                phase_clock,      # 2
                joint_pos_rel,    # 14
                joint_vel,        # 14
                self.prev_action, # 14
                rot_rad,          # 1
            ],
            dtype=np.float32,
        )
        return obs
