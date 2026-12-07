"""Pydantic data schemas for the JARVIS Robotics API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class RobotModelSummary(BaseModel):
    name: str = Field(..., description="Unique model identifier or preset name")
    file_path: str = Field(..., description="Path to MJCF XML file")
    source: str = Field(..., description="Model provenance or dataset origin")
    license: str = Field(..., description="Model licensing terms")
    description: str = Field(..., description="Brief model summary")
    is_preset: bool = Field(default=False, description="Whether this is a built-in verified model")


class RoboticsStatusResponse(BaseModel):
    is_available: bool = Field(
        ..., description="Whether robotics environment and MuJoCo are operational"
    )
    python_path: str = Field(..., description="Robotics virtual environment interpreter")
    robotics_root: str = Field(..., description="Robotics working root directory")
    mujoco_version: str | None = None
    gymnasium_version: str | None = None
    sb3_version: str | None = None
    torch_version: str | None = None
    current_model: str = "unitree_g1"
    sim_running: bool = False
    viewer_active: bool = False


class SimulationResetRequest(BaseModel):
    model_name: str = Field(
        default="unitree_g1", description="Model name or preset key to initialize"
    )
    seed: int | None = Field(default=None, description="Optional random seed for initial state")


class SimulationStepRequest(BaseModel):
    action: list[float] | None = Field(default=None, description="Actuator control inputs")
    steps: int = Field(default=1, ge=1, le=1000, description="Number of physics steps to advance")


class SimulationPerturbRequest(BaseModel):
    force_vector: list[float] = Field(
        default_factory=lambda: [0.0, 0.0, 0.0], description="3D Force vector in Newtons"
    )
    duration_steps: int = Field(default=10, ge=1, le=500, description="Duration in physics steps")
    body_id: int | str | None = Field(default=None, description="Target body ID or name, defaults to torso")


class SimulationStateResponse(BaseModel):
    step_count: int
    sim_time_s: float
    torso_pos: list[float]
    torso_euler_deg: list[float]
    is_upright: bool
    has_fallen: bool
    active_contact_count: int
    kinetic_energy_joules: float
    potential_energy_joules: float
    qpos: list[float] | None = None
    qvel: list[float] | None = None
    ctrl: list[float] | None = None
    body_poses: dict[str, dict[str, list[float]]] | None = None
    geom_poses: dict[str, dict[str, list[float]]] | None = None
    frame_base64: str | None = None
