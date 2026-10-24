"""Real MuJoCo physics simulation engine with kinematics, contacts, and fall detection."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import mujoco
import numpy as np

from robotics.models.loader import ModelLoader


def quat_to_euler(quat: np.ndarray) -> tuple[float, float, float]:
    """Convert MuJoCo quaternion [w, x, y, z] to Euler roll, pitch, yaw in radians."""
    w, x, y, z = quat[0], quat[1], quat[2], quat[3]
    # Roll (x-axis rotation)
    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr_cosp, cosr_cosp)

    # Pitch (y-axis rotation)
    sinp = 2.0 * (w * y - z * x)
    if abs(sinp) >= 1.0:
        pitch = math.copysign(math.pi / 2.0, sinp)
    else:
        pitch = math.asin(sinp)

    # Yaw (z-axis rotation)
    siny_cosp = 2.0 * (w * z + x * y)
    cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny_cosp, cosy_cosp)

    return roll, pitch, yaw


@dataclass
class SimulationState:
    """Snapshot of robot physical state in MuJoCo simulation."""

    step_count: int
    sim_time_s: float
    torso_pos: list[float]
    torso_quat: list[float]
    torso_euler_deg: list[float]
    torso_linvel: list[float]
    center_of_mass: list[float]
    is_upright: bool
    has_fallen: bool
    active_contact_count: int
    kinetic_energy_joules: float
    potential_energy_joules: float
    qpos: list[float]
    qvel: list[float]
    ctrl: list[float]
    body_poses: dict[str, dict[str, list[float]]] = field(default_factory=dict)
    geom_poses: dict[str, dict[str, list[float]]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert state snapshot to JSON-serializable dictionary."""
        return asdict(self)


class SimulationEngine:
    """Wraps MuJoCo MjModel and MjData, providing stepping, disturbance, and telemetry."""

    def __init__(
        self,
        model_identifier: str | Path = "unitree_g1",
        fall_height_threshold: float = 0.8,
        max_tilt_deg: float = 45.0,
        custom_assets_dir: Path | str | None = None,
    ) -> None:
        self.loader = ModelLoader(custom_assets_dir=custom_assets_dir)
        if "g1" in str(model_identifier).lower():
            self.fall_height_threshold = 0.45
        else:
            self.fall_height_threshold = fall_height_threshold
        self.max_tilt_rad = math.radians(max_tilt_deg)
        self.step_count = 0

        self.model, self.model_info = self.loader.load(model_identifier)
        self.data = mujoco.MjData(self.model)
        self.default_ctrl = np.zeros(self.model.nu, dtype=np.float64)

        # Cache torso body ID if present, otherwise default to first non-world body
        self.torso_body_id = 1
        for i in range(self.model.nbody):
            name = (mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, i) or "").lower()
            if "torso" in name or "trunk" in name or "pelvis" in name:
                self.torso_body_id = i
                break

        # Perturbation state: {body_id: (force_torque_6d, remaining_steps)}
        self._active_perturbations: dict[int, tuple[np.ndarray, int]] = {}

        # Reset to initial stable configuration
        self.reset()

    def reset(self, seed: int | None = None) -> SimulationState:
        """Reset simulation physics to initial keyframe or default QPOS."""
        mujoco.mj_resetData(self.model, self.data)
        self.step_count = 0
        self._active_perturbations.clear()

        # If model has keyframes (e.g. humanoid starting standing), load keyframe 0
        if self.model.nkey > 0:
            mujoco.mj_resetDataKeyframe(self.model, self.data, 0)

        # Settle forward kinematics
        mujoco.mj_forward(self.model, self.data)
        self.default_ctrl = np.copy(self.data.ctrl)

        return self.get_state()

    def apply_perturbation(
        self,
        force_vector: list[float] | tuple[float, float, float],
        duration_steps: int = 10,
        body_id: int | None = None,
        body_name: str | None = None,
    ) -> None:
        """Apply an external 3D impulse force to torso or specified body for N steps."""
        target_id = body_id if body_id is not None else self.torso_body_id
        if body_name:
            named_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, body_name)
            if named_id >= 0:
                target_id = named_id

        wrench = np.zeros(6, dtype=np.float64)
        wrench[0:3] = np.array(force_vector, dtype=np.float64)
        self._active_perturbations[target_id] = (wrench, max(1, duration_steps))

    def _advance_physics(self, action: np.ndarray | list[float] | None = None) -> None:
        """Advance one physics timestep without computing full state snapshot."""
        if action is not None:
            act_array = np.asarray(action, dtype=np.float64)
            if act_array.shape[0] != self.model.nu:
                raise ValueError(
                    f"Action dimension mismatch: received {act_array.shape[0]}, expected {self.model.nu}"
                )

            # Apply control limits if defined
            for i in range(self.model.nu):
                ctrl_val = act_array[i]
                if self.model.actuator_ctrllimited[i]:
                    low = self.model.actuator_ctrlrange[i, 0]
                    high = self.model.actuator_ctrlrange[i, 1]
                    ctrl_val = np.clip(ctrl_val, low, high)
                self.data.ctrl[i] = ctrl_val
        else:
            self.data.ctrl[:] = self.default_ctrl

        # Apply and decrement perturbations
        self.data.xfrc_applied[:] = 0.0
        expired_bodies: list[int] = []
        for body_id, (wrench, remaining) in self._active_perturbations.items():
            self.data.xfrc_applied[body_id] = wrench
            if remaining <= 1:
                expired_bodies.append(body_id)
            else:
                self._active_perturbations[body_id] = (wrench, remaining - 1)
        for b in expired_bodies:
            del self._active_perturbations[b]

        # Advance physics
        mujoco.mj_step(self.model, self.data)
        self.step_count += 1

    def step(self, action: np.ndarray | list[float] | None = None) -> SimulationState:
        """Apply control actuators and step physics forward by one timestep."""
        self._advance_physics(action)
        return self.get_state()

    def step_n(
        self, n_steps: int, action: np.ndarray | list[float] | None = None
    ) -> SimulationState:
        """Step physics forward by multiple timesteps consecutively, snapshotting state at end."""
        for _ in range(max(1, n_steps)):
            self._advance_physics(action)
        return self.get_state()

    def get_state(self) -> SimulationState:
        """Compute and return current physical and kinematic state metrics."""
        # Torso position and orientation
        torso_xpos = self.data.xpos[self.torso_body_id]
        torso_quat = self.data.xquat[self.torso_body_id]
        roll, pitch, yaw = quat_to_euler(torso_quat)
        roll_deg = math.degrees(roll)
        pitch_deg = math.degrees(pitch)
        yaw_deg = math.degrees(yaw)

        # Torso height
        torso_z = float(torso_xpos[2])

        # Center of mass calculation
        total_mass = float(np.sum(self.model.body_mass))
        if total_mass > 0:
            com = np.sum(self.data.xipos * self.model.body_mass[:, None], axis=0) / total_mass
        else:
            com = torso_xpos

        # Upright & Fall detection
        tilt_magnitude_rad = math.sqrt(roll * roll + pitch * pitch)
        has_fallen = bool(torso_z < self.fall_height_threshold or tilt_magnitude_rad > self.max_tilt_rad)
        is_upright = bool(not has_fallen and torso_z >= self.fall_height_threshold)

        # Torso linear velocity (from qvel root if freejoint exists, else finite diff)
        torso_linvel = [float(self.data.qvel[0]), float(self.data.qvel[1]), float(self.data.qvel[2])] if self.model.nv >= 3 else [0.0, 0.0, 0.0]

        # Energies
        kinetic_energy = float(0.5 * np.dot(self.data.qvel, self.data.qvel))  # scalar proxy
        potential_energy = float(total_mass * 9.81 * com[2])

        # Active contact count with non-self geoms
        contact_count = int(self.data.ncon)

        # Per-body world Cartesian position and quaternion orientation for 3D physics rendering
        body_poses: dict[str, dict[str, list[float]]] = {}
        for i in range(1, self.model.nbody):
            bname = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, i)
            if bname:
                body_poses[bname] = {
                    "pos": [round(float(x), 5) for x in self.data.xpos[i]],
                    "quat": [round(float(x), 5) for x in self.data.xquat[i]],
                }

        # Per-geom world Cartesian position and quaternion for compiled visual meshes
        geom_poses: dict[str, dict[str, list[float]]] = {}
        for i in range(self.model.ngeom):
            if self.model.geom_group[i] == 2 and self.model.geom_type[i] == mujoco.mjtGeom.mjGEOM_MESH:
                mat = np.ascontiguousarray(self.data.geom_xmat[i], dtype=np.float64)
                quat = np.zeros(4, dtype=np.float64)
                mujoco.mju_mat2Quat(quat, mat)
                geom_poses[str(i)] = {
                    "pos": [round(float(x), 5) for x in self.data.geom_xpos[i]],
                    "quat": [round(float(x), 5) for x in quat],
                }

        return SimulationState(
            step_count=self.step_count,
            sim_time_s=float(self.data.time),
            torso_pos=[float(x) for x in torso_xpos],
            torso_quat=[float(x) for x in torso_quat],
            torso_euler_deg=[roll_deg, pitch_deg, yaw_deg],
            torso_linvel=torso_linvel,
            center_of_mass=[float(x) for x in com],
            is_upright=is_upright,
            has_fallen=has_fallen,
            active_contact_count=contact_count,
            kinetic_energy_joules=kinetic_energy,
            potential_energy_joules=potential_energy,
            qpos=[float(x) for x in self.data.qpos],
            qvel=[float(x) for x in self.data.qvel],
            ctrl=[float(x) for x in self.data.ctrl],
            body_poses=body_poses,
            geom_poses=geom_poses,
        )
