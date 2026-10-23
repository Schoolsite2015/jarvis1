"""Comprehensive MuJoCo robot model kinematics, limits, and compatibility inspector."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import mujoco

JOINT_TYPE_NAMES = {
    mujoco.mjtJoint.mjJNT_FREE: "free",
    mujoco.mjtJoint.mjJNT_BALL: "ball",
    mujoco.mjtJoint.mjJNT_SLIDE: "slide",
    mujoco.mjtJoint.mjJNT_HINGE: "hinge",
}

SENSOR_TYPE_NAMES = {
    mujoco.mjtSensor.mjSENS_ACCELEROMETER: "accelerometer",
    mujoco.mjtSensor.mjSENS_GYRO: "gyro",
    mujoco.mjtSensor.mjSENS_MAGNETOMETER: "magnetometer",
    mujoco.mjtSensor.mjSENS_TOUCH: "touch",
    mujoco.mjtSensor.mjSENS_JOINTPOS: "joint_pos",
    mujoco.mjtSensor.mjSENS_JOINTVEL: "joint_vel",
    mujoco.mjtSensor.mjSENS_FRAMEPOS: "frame_pos",
    mujoco.mjtSensor.mjSENS_FRAMEQUAT: "frame_quat",
    mujoco.mjtSensor.mjSENS_FRAMEXAXIS: "frame_xaxis",
    mujoco.mjtSensor.mjSENS_FRAMEYAXIS: "frame_yaxis",
    mujoco.mjtSensor.mjSENS_FRAMEZAXIS: "frame_zaxis",
    mujoco.mjtSensor.mjSENS_FRAMELINVEL: "frame_linvel",
    mujoco.mjtSensor.mjSENS_FRAMEANGVEL: "frame_angvel",
}


@dataclass
class BodyInspection:
    name: str
    id: int
    parent_id: int
    mass_kg: float
    pos: list[float]
    geom_count: int


@dataclass
class JointInspection:
    name: str
    id: int
    type: str
    is_limited: bool
    range_rad_or_m: list[float] | None
    axis: list[float]
    damping: float


@dataclass
class ActuatorInspection:
    name: str
    id: int
    target_joint: str | None
    is_limited: bool
    ctrl_range: list[float] | None
    gear: list[float]


@dataclass
class SensorInspection:
    name: str
    id: int
    type: str
    dim: int


@dataclass
class ModelInspectionReport:
    """Full kinematic, actuator, sensor, and compatibility report for a MuJoCo model."""

    model_name: str
    source_path: str
    timestep_s: float
    gravity: list[float]
    total_mass_kg: float
    nq_generalized_coords: int
    nv_degrees_of_freedom: int
    nu_actuators: int
    body_count: int
    joint_count: int
    actuator_count: int
    sensor_count: int
    geom_count: int
    bodies: list[BodyInspection] = field(default_factory=list)
    joints: list[JointInspection] = field(default_factory=list)
    actuators: list[ActuatorInspection] = field(default_factory=list)
    sensors: list[SensorInspection] = field(default_factory=list)
    missing_assets: list[str] = field(default_factory=list)
    compatibility_warnings: list[str] = field(default_factory=list)
    is_valid_humanoid: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert report to JSON-serializable dictionary."""
        return asdict(self)

    def summary_text(self) -> str:
        """Produce human-readable terminal summary."""
        lines = [
            f"=== Model Inspection: {self.model_name} ===",
            f"Source: {self.source_path}",
            f"Timestep: {self.timestep_s * 1000:.2f} ms | Gravity: {self.gravity}",
            f"Total Mass: {self.total_mass_kg:.2f} kg",
            f"Degrees of Freedom: nv={self.nv_degrees_of_freedom}, Generalized coords: nq={self.nq_generalized_coords}",
            f"Kinematics: {self.body_count} bodies, {self.joint_count} joints, {self.geom_count} geoms",
            f"Actuation: {self.actuator_count} actuators",
            f"Sensors: {self.sensor_count} sensors",
            f"Humanoid Validation: {'PASS' if self.is_valid_humanoid else 'INCOMPLETE/CUSTOM'}",
        ]
        if self.compatibility_warnings:
            lines.append("Warnings:")
            for w in self.compatibility_warnings:
                lines.append(f"  - [WARN] {w}")
        return "\n".join(lines)


class ModelInspector:
    """Inspects compiled MjModel objects and generates detailed structural reports."""

    @staticmethod
    def inspect(model: mujoco.MjModel, source_path: str = "<in-memory>") -> ModelInspectionReport:
        """Analyze model kinematic tree, limits, actuators, sensors, and integrity."""
        # 1. Bodies
        bodies: list[BodyInspection] = []
        body_geom_counts: dict[int, int] = {i: 0 for i in range(model.nbody)}
        for g_idx in range(model.ngeom):
            b_id = int(model.geom_bodyid[g_idx])
            body_geom_counts[b_id] = body_geom_counts.get(b_id, 0) + 1

        total_mass = float(sum(model.body_mass))

        for b_idx in range(model.nbody):
            b_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, b_idx) or f"body_{b_idx}"
            bodies.append(
                BodyInspection(
                    name=b_name,
                    id=b_idx,
                    parent_id=int(model.body_parentid[b_idx]),
                    mass_kg=float(model.body_mass[b_idx]),
                    pos=[float(x) for x in model.body_pos[b_idx]],
                    geom_count=body_geom_counts.get(b_idx, 0),
                )
            )

        # 2. Joints
        joints: list[JointInspection] = []
        has_free_root = False
        for j_idx in range(model.njnt):
            j_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, j_idx) or f"joint_{j_idx}"
            j_type_enum = model.jnt_type[j_idx]
            j_type = JOINT_TYPE_NAMES.get(j_type_enum, f"type_{j_type_enum}")

            if j_type == "free":
                has_free_root = True

            is_limited = bool(model.jnt_limited[j_idx])
            j_range = (
                [float(model.jnt_range[j_idx][0]), float(model.jnt_range[j_idx][1])]
                if is_limited
                else None
            )
            axis = [float(x) for x in model.jnt_axis[j_idx]]

            # Damping lookup via dofadr
            dof_adr = model.jnt_dofadr[j_idx]
            damping = float(model.dof_damping[dof_adr]) if dof_adr >= 0 else 0.0

            joints.append(
                JointInspection(
                    name=j_name,
                    id=j_idx,
                    type=j_type,
                    is_limited=is_limited,
                    range_rad_or_m=j_range,
                    axis=axis,
                    damping=damping,
                )
            )

        # 3. Actuators
        actuators: list[ActuatorInspection] = []
        for a_idx in range(model.nu):
            a_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_ACTUATOR, a_idx) or f"actuator_{a_idx}"
            is_limited = bool(model.actuator_ctrllimited[a_idx])
            ctrl_range = (
                [float(model.actuator_ctrlrange[a_idx][0]), float(model.actuator_ctrlrange[a_idx][1])]
                if is_limited
                else None
            )

            # Target joint if transmission is joint
            target_joint: str | None = None
            if model.actuator_trntype[a_idx] == mujoco.mjtTrn.mjTRN_JOINT:
                j_id = model.actuator_trnid[a_idx][0]
                target_joint = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, j_id)

            gear = [float(x) for x in model.actuator_gear[a_idx]]

            actuators.append(
                ActuatorInspection(
                    name=a_name,
                    id=a_idx,
                    target_joint=target_joint,
                    is_limited=is_limited,
                    ctrl_range=ctrl_range,
                    gear=gear,
                )
            )

        # 4. Sensors
        sensors: list[SensorInspection] = []
        for s_idx in range(model.nsensor):
            s_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_SENSOR, s_idx) or f"sensor_{s_idx}"
            s_type_enum = model.sensor_type[s_idx]
            s_type = SENSOR_TYPE_NAMES.get(s_type_enum, f"sensor_type_{s_type_enum}")
            s_dim = int(model.sensor_dim[s_idx])
            sensors.append(
                SensorInspection(
                    name=s_name,
                    id=s_idx,
                    type=s_type,
                    dim=s_dim,
                )
            )

        # 5. Compatibility Checks & Warnings
        warnings: list[str] = []
        if model.opt.timestep <= 0.0 or model.opt.timestep > 0.05:
            warnings.append(
                f"Unusual simulation timestep: {model.opt.timestep}s. Recommended range is 0.001s to 0.01s."
            )

        if not has_free_root:
            warnings.append(
                "Model has no root freejoint; base is anchored to world. Humanoid cannot walk across ground."
            )

        unactuated_hinges = [
            j.name
            for j in joints
            if j.type in ("hinge", "slide")
            and not any(a.target_joint == j.name for a in actuators)
        ]
        if unactuated_hinges:
            warnings.append(
                f"Unactuated articulated joints detected ({len(unactuated_hinges)}): {unactuated_hinges[:3]}..."
            )

        # Humanoid structural checks: requires torso, legs/thighs/feet
        body_names_lower = {b.name.lower() for b in bodies}
        has_torso = any("torso" in b or "trunk" in b for b in body_names_lower)
        has_legs = any("thigh" in b or "leg" in b or "hip" in b for b in body_names_lower)
        has_feet = any("foot" in b or "shin" in b or "ankle" in b for b in body_names_lower)

        is_valid_humanoid = bool(has_torso and has_legs and has_feet and has_free_root and model.nu >= 4)

        return ModelInspectionReport(
            model_name=mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, 1) or Path(source_path).stem,
            source_path=source_path,
            timestep_s=float(model.opt.timestep),
            gravity=[float(x) for x in model.opt.gravity],
            total_mass_kg=total_mass,
            nq_generalized_coords=int(model.nq),
            nv_degrees_of_freedom=int(model.nv),
            nu_actuators=int(model.nu),
            body_count=int(model.nbody),
            joint_count=int(model.njnt),
            actuator_count=int(model.nu),
            sensor_count=int(model.nsensor),
            geom_count=int(model.ngeom),
            bodies=bodies,
            joints=joints,
            actuators=actuators,
            sensors=sensors,
            missing_assets=[],
            compatibility_warnings=warnings,
            is_valid_humanoid=is_valid_humanoid,
        )
