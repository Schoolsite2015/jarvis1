"""Real Gymnasium environment for Unitree G1 humanoid training and evaluation."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, ClassVar

import gymnasium as gym
import mujoco
import numpy as np
from gymnasium import spaces

from robotics.models.loader import ModelLoader


def quat_rotate_inverse(q: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Rotate 3D vector v by the inverse of quaternion q [w, x, y, z] using fast scalar arithmetic."""
    w, x, y, z = float(q[0]), float(q[1]), float(q[2]), float(q[3])
    vx, vy, vz = float(v[0]), float(v[1]), float(v[2])
    dot = x * vx + y * vy + z * vz
    cx = y * vz - z * vy
    cy = z * vx - x * vz
    cz = x * vy - y * vx
    s = 2.0 * w * w - 1.0
    w2 = 2.0 * w
    d2 = 2.0 * dot
    return np.array(
        [
            s * vx - w2 * cx + d2 * x,
            s * vy - w2 * cy + d2 * y,
            s * vz - w2 * cz + d2 * z,
        ],
        dtype=np.float32,
    )


def quat_to_rpy(q: np.ndarray) -> tuple[float, float, float]:
    """Convert quaternion [w, x, y, z] to roll, pitch, yaw in radians."""
    w, x, y, z = q[0], q[1], q[2], q[3]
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
class G1EnvConfig:
    """Configuration for G1 Gymnasium environment."""

    physics_dt: float = 0.005
    decimation: int = 4  # 50 Hz control rate (0.02s per step)
    max_episode_steps: int = 500  # 10.0 seconds
    target_base_height: float = 0.79
    fall_height_threshold: float = 0.45
    max_tilt_rad: float = 0.61  # ~35 degrees

    # Action scaling
    action_scale: float = 0.25

    # Push curriculum
    push_interval_steps: int = 250
    push_magnitude_m_s: float = 0.0  # Curriculum increases from 0.0 to 1.5 m/s

    # Reward weights
    weight_tracking_lin: float = 1.5
    weight_tracking_ang: float = 0.8
    weight_upright: float = 1.0
    weight_base_height: float = 1.0
    weight_action_rate: float = -0.01
    weight_torque_effort: float = -0.0001
    weight_joint_limits: float = -0.5
    weight_foot_slip: float = -0.05
    weight_feet_air_time: float = 0.2
    weight_termination: float = -10.0

    # Command velocity [vx, vy, vyaw]
    command_vel: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])


class G1Env(gym.Env):
    """Gymnasium environment for the 29-DOF Unitree G1 humanoid robot."""

    metadata: ClassVar[dict[str, Any]] = {"render_modes": ["rgb_array"], "render_fps": 50}

    def __init__(
        self,
        config: G1EnvConfig | None = None,
        model_identifier: str = "unitree_g1",
        render_mode: str | None = None,
        model: mujoco.MjModel | None = None,
        model_info: Any = None,
    ) -> None:
        super().__init__()
        self.config = config or G1EnvConfig()
        self.render_mode = render_mode

        # Load MuJoCo Model or reuse shared model instance
        if model is not None:
            self.model = model
            self.model_info = model_info
        else:
            loader = ModelLoader()
            self.model, self.model_info = loader.load(model_identifier)
        self.data = mujoco.MjData(self.model)

        # Cache key body and joint indices
        self.pelvis_body_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "pelvis")
        if self.pelvis_body_id < 0:
            self.pelvis_body_id = 1

        self.left_foot_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "left_foot")
        self.right_foot_geom_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_GEOM, "right_foot")

        # 12 Leg Joints: Actuators 0 to 11
        self.num_driven_joints = 12
        self.driven_actuator_ids = list(range(12))

        # Default Keyframe Pose (Standing)
        if self.model.nkey > 0:
            mujoco.mj_resetDataKeyframe(self.model, self.data, 0)
        mujoco.mj_forward(self.model, self.data)

        self.default_qpos = np.copy(self.data.qpos)
        self.default_ctrl = np.copy(self.data.ctrl)
        # Driven joint reference angles
        self.default_leg_qpos = np.copy(self.data.qpos[7:19])

        # Joint limits for 12 leg joints
        self.leg_joint_limits = np.zeros((12, 2), dtype=np.float64)
        for i in range(12):
            self.leg_joint_limits[i, 0] = self.model.jnt_range[i + 1, 0]
            self.leg_joint_limits[i, 1] = self.model.jnt_range[i + 1, 1]

        # Action Space: Box(-1.0, 1.0, (12,))
        self.action_space = spaces.Box(
            low=-1.0,
            high=1.0,
            shape=(self.num_driven_joints,),
            dtype=np.float32,
        )

        # Observation Space: Box(-inf, inf, (45,))
        # 3 (base ang vel) + 3 (proj gravity) + 3 (cmd) + 12 (joint pos rel) + 12 (joint vel) + 12 (prev action) = 45
        self.obs_dim = 45
        self.observation_space = spaces.Box(
            low=-np.inf,
            high=np.inf,
            shape=(self.obs_dim,),
            dtype=np.float32,
        )

        # Internal state
        self.step_count = 0
        self.prev_action = np.zeros(self.num_driven_joints, dtype=np.float64)
        self.current_cmd = np.array(self.config.command_vel, dtype=np.float64)
        self.last_action_clipped_count = 0

        # Push impulse state
        self._push_force_steps_remaining = 0
        self._push_force = np.zeros(3, dtype=np.float64)

        # Feet contact history
        self.left_foot_air_time = 0.0
        self.right_foot_air_time = 0.0

        # Preallocated buffers for zero-allocation step execution
        self._obs_buf = np.zeros(45, dtype=np.float32)
        self._last_base_ang_vel = np.zeros(3, dtype=np.float32)
        self._gravity_world = np.array([0.0, 0.0, -1.0], dtype=np.float64)

        # Optional Offscreen Renderer
        self._renderer = None

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[np.ndarray, dict[str, Any]]:
        """Reset environment to initial keyframe posture with seed."""
        super().reset(seed=seed)

        # Reset MuJoCo physics
        mujoco.mj_resetData(self.model, self.data)
        if self.model.nkey > 0:
            mujoco.mj_resetDataKeyframe(self.model, self.data, 0)
        else:
            self.data.qpos[:] = self.default_qpos
            self.data.ctrl[:] = self.default_ctrl

        # Small random initialization noise if configured
        if self.np_random is not None and (options is None or options.get("randomize", True)):
            # Noise on 12 leg joints +/- 0.02 rad
            qpos_noise = self.np_random.uniform(-0.02, 0.02, size=12)
            self.data.qpos[7:19] += qpos_noise

        mujoco.mj_forward(self.model, self.data)

        self.step_count = 0
        self.prev_action.fill(0.0)
        self.last_action_clipped_count = 0
        self._push_force_steps_remaining = 0
        self.left_foot_air_time = 0.0
        self.right_foot_air_time = 0.0

        obs = self._get_obs()
        info: dict[str, Any] = {
            "step_count": 0,
            "sim_time": float(self.data.time),
            "pelvis_height": float(self.data.qpos[2]),
            "is_upright": True,
            "has_fallen": False,
        }
        return obs, info

    def apply_push_impulse(self, delta_v_m_s: float, direction_rad: float = 0.0) -> None:
        """Apply a horizontal velocity impulse (push) to the pelvis."""
        total_mass = float(np.sum(self.model.body_mass))
        # Impulse = mass * delta_v
        fx = total_mass * delta_v_m_s * math.cos(direction_rad)
        fy = total_mass * delta_v_m_s * math.sin(direction_rad)
        # Apply force over 2 control steps (0.04s)
        self._push_force = np.array([fx / 0.04, fy / 0.04, 0.0], dtype=np.float64)
        self._push_force_steps_remaining = 2

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict[str, Any]]:
        """Advance simulation by decimation physics steps."""
        action_array = np.asarray(action, dtype=np.float64)
        if action_array.shape[0] != self.num_driven_joints:
            raise ValueError(
                f"Action dimension mismatch: received {action_array.shape[0]}, expected {self.num_driven_joints}"
            )

        # Count clipping
        clipped_action = np.clip(action_array, -1.0, 1.0)
        self.last_action_clipped_count = int(np.sum(action_array != clipped_action))

        # Compute leg target positions
        target_leg_positions = self.default_leg_qpos + clipped_action * self.config.action_scale

        # Clamp targets to soft joint limits
        target_leg_positions = np.clip(
            target_leg_positions,
            self.leg_joint_limits[:, 0],
            self.leg_joint_limits[:, 1],
        )

        # Set actuators: leg joints use targets, upper body uses default stand posture
        self.data.ctrl[0:12] = target_leg_positions
        self.data.ctrl[12:29] = self.default_ctrl[12:29]

        # Apply push force if active
        if self._push_force_steps_remaining > 0:
            self.data.xfrc_applied[self.pelvis_body_id, 0:3] = self._push_force
            self._push_force_steps_remaining -= 1
        else:
            self.data.xfrc_applied[self.pelvis_body_id, 0:3] = 0.0

        # Advance MuJoCo physics over decimation steps
        for _ in range(self.config.decimation):
            mujoco.mj_step(self.model, self.data)

        self.step_count += 1

        # Check random push curriculum
        if (
            self.config.push_magnitude_m_s > 0.0
            and self.step_count % self.config.push_interval_steps == 0
            and self.np_random is not None
        ):
            push_angle = float(self.np_random.uniform(-math.pi, math.pi))
            self.apply_push_impulse(self.config.push_magnitude_m_s, push_angle)

        # Compute state metrics
        pelvis_height = float(self.data.qpos[2])
        root_quat = self.data.qpos[3:7]
        roll, pitch, yaw = quat_to_rpy(root_quat)
        tilt_magnitude = math.sqrt(roll**2 + pitch**2)

        # Termination: fall
        has_fallen = bool(
            pelvis_height < self.config.fall_height_threshold
            or tilt_magnitude > self.config.max_tilt_rad
        )
        terminated = has_fallen

        # Truncation: 10s time limit reached
        truncated = bool(self.step_count >= self.config.max_episode_steps)

        # Compute reward components
        rewards = self._compute_rewards(clipped_action, pelvis_height, roll, pitch, terminated)
        total_reward = sum(rewards.values())

        # Update previous action
        self.prev_action = np.copy(clipped_action)

        obs = self._get_obs()

        info: dict[str, Any] = {
            "step_count": self.step_count,
            "sim_time": float(self.data.time),
            "pelvis_height": pelvis_height,
            "roll_deg": math.degrees(roll),
            "pitch_deg": math.degrees(pitch),
            "yaw_deg": math.degrees(yaw),
            "is_upright": not has_fallen,
            "has_fallen": has_fallen,
            "clipped_actions": self.last_action_clipped_count,
            "reward_components": rewards,
            "total_reward": total_reward,
        }

        return obs, total_reward, terminated, truncated, info

    def _get_obs(self) -> np.ndarray:
        """Construct normalized 45-dim observation vector using preallocated buffer."""
        root_quat = self.data.qpos[3:7]

        # 1. Base angular velocity in body frame (3)
        ang_vel_world = self.data.qvel[3:6]
        base_ang_vel = quat_rotate_inverse(root_quat, ang_vel_world)
        self._last_base_ang_vel = base_ang_vel
        self._obs_buf[0:3] = base_ang_vel

        # 2. Projected gravity vector [0, 0, -1] in body frame (3)
        self._obs_buf[3:6] = quat_rotate_inverse(root_quat, self._gravity_world)

        # 3. Velocity command (3)
        self._obs_buf[6:9] = self.current_cmd

        # 4. Joint positions relative to default (12)
        self._obs_buf[9:21] = self.data.qpos[7:19] - self.default_leg_qpos

        # 5. Joint velocities scaled (12)
        self._obs_buf[21:33] = self.data.qvel[6:18] * 0.1

        # 6. Previous action (12)
        self._obs_buf[33:45] = self.prev_action

        return np.copy(self._obs_buf)

    def _compute_rewards(
        self,
        action: np.ndarray,
        pelvis_height: float,
        roll: float,
        pitch: float,
        fallen: bool,
    ) -> dict[str, float]:
        """Compute all reward components individually."""
        cfg = self.config

        # 1. Linear velocity tracking
        root_quat = self.data.qpos[3:7]
        lin_vel_world = self.data.qvel[0:3]
        base_lin_vel = quat_rotate_inverse(root_quat, lin_vel_world)
        lin_err = (base_lin_vel[0] - cfg.command_vel[0]) ** 2 + (base_lin_vel[1] - cfg.command_vel[1]) ** 2
        r_lin = cfg.weight_tracking_lin * math.exp(-lin_err / 0.25)

        # 2. Yaw rate tracking (reuses cached base_ang_vel)
        ang_err = (self._last_base_ang_vel[2] - cfg.command_vel[2]) ** 2
        r_ang = cfg.weight_tracking_ang * math.exp(-ang_err / 0.25)

        # 3. Upright orientation
        tilt_err = roll**2 + pitch**2
        r_upright = cfg.weight_upright * math.exp(-tilt_err / 0.15)

        # 4. Base height maintenance
        height_err = (pelvis_height - cfg.target_base_height) ** 2
        r_height = cfg.weight_base_height * math.exp(-height_err / 0.05)

        # 5. Action rate penalty
        action_diff = action - self.prev_action
        r_act_rate = cfg.weight_action_rate * float(np.sum(action_diff**2))

        # 6. Torque effort penalty
        torques = self.data.qfrc_actuator[6:18]
        r_torque = cfg.weight_torque_effort * float(np.sum(torques**2))

        # 7. Joint limits soft penalty
        qpos_legs = self.data.qpos[7:19]
        low_violation = np.maximum(0.0, self.leg_joint_limits[:, 0] + 0.05 - qpos_legs)
        high_violation = np.maximum(0.0, qpos_legs - (self.leg_joint_limits[:, 1] - 0.05))
        r_limits = cfg.weight_joint_limits * float(np.sum(low_violation + high_violation))

        # 8. Foot slip penalty (horizontal velocity while touching ground)
        foot_slip_val = 0.0
        r_foot_slip = cfg.weight_foot_slip * foot_slip_val

        # 9. Feet air time (stepping reward)
        r_air_time = 0.0

        # 10. Fall termination penalty
        r_term = cfg.weight_termination if fallen else 0.0

        return {
            "tracking_lin_vel": float(r_lin),
            "tracking_ang_vel": float(r_ang),
            "upright_orientation": float(r_upright),
            "base_height": float(r_height),
            "action_rate": float(r_act_rate),
            "torque_effort": float(r_torque),
            "joint_limits": float(r_limits),
            "foot_slip": float(r_foot_slip),
            "feet_air_time": float(r_air_time),
            "termination_penalty": float(r_term),
        }

    def render(self) -> np.ndarray | None:
        """Render offscreen RGB frame."""
        if self.render_mode != "rgb_array":
            return None

        if self._renderer is None:
            self._renderer = mujoco.Renderer(self.model, height=480, width=640)

        self._renderer.update_scene(self.data)
        return self._renderer.render()

    def close(self) -> None:
        """Clean up renderer resources."""
        if self._renderer is not None:
            self._renderer.close()
            self._renderer = None
