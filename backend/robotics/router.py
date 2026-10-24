"""FastAPI route definitions for the JARVIS Robotics subsystem."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException

from backend.robotics.bridge import robotics_bridge
from backend.robotics.models import (
    RoboticsStatusResponse,
    RobotModelSummary,
    SimulationPerturbRequest,
    SimulationResetRequest,
    SimulationStateResponse,
    SimulationStepRequest,
)

router = APIRouter(prefix="/robotics", tags=["Robotics"])
logger = logging.getLogger("backend.robotics.router")


@router.get("/status", response_model=RoboticsStatusResponse)
async def get_robotics_status() -> RoboticsStatusResponse:
    """Retrieve operational status, package versions, and active model."""
    return await robotics_bridge.get_status()


@router.get("/models", response_model=list[RobotModelSummary])
async def list_robot_models() -> list[RobotModelSummary]:
    """List all registered humanoid robot models and presets."""
    try:
        return await robotics_bridge.list_models()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/models/{model_name}/inspect")
async def inspect_robot_model(model_name: str) -> dict[str, Any]:
    """Inspect kinematic chain, limits, sensors, and compatibility of a model."""
    try:
        return await robotics_bridge.inspect_model(model_name)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/simulation/reset", response_model=SimulationStateResponse)
async def reset_simulation(req: SimulationResetRequest) -> SimulationStateResponse:
    """Reset the MuJoCo simulation environment."""
    try:
        return await robotics_bridge.reset_simulation(model_name=req.model_name, seed=req.seed)
    except Exception as exc:
        logger.exception("Robotics router reset error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/simulation/step", response_model=SimulationStateResponse)
async def step_simulation(req: SimulationStepRequest) -> SimulationStateResponse:
    """Step physics simulation forward with optional actuator controls."""
    try:
        return await robotics_bridge.step_simulation(action=req.action, steps=req.steps)
    except Exception as exc:
        logger.exception("Robotics router step error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/simulation/perturb")
async def perturb_simulation(req: SimulationPerturbRequest) -> dict[str, Any]:
    """Apply an impulse force/torque perturbation to the simulated robot."""
    try:
        return await robotics_bridge.apply_perturbation(
            force_vector=req.force_vector,
            duration_steps=req.duration_steps,
            body_id=req.body_id,
        )
    except Exception as exc:
        logger.exception("Robotics router perturb error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/simulation/state", response_model=SimulationStateResponse)
async def get_simulation_state() -> SimulationStateResponse:
    """Retrieve current physical simulation telemetry, posture, and energies."""
    try:
        return await robotics_bridge.get_state()
    except Exception as exc:
        logger.exception("Robotics router state error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/simulation/frame")
async def get_simulation_frame(camera: str | None = None) -> dict[str, str]:
    """Capture offscreen rendered frame as base64 PNG data URL."""
    try:
        data_url = await robotics_bridge.render_frame(camera=camera)
        return {"frame_base64": data_url}
    except Exception as exc:
        logger.exception("Robotics router frame error: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/viewer/launch")
async def launch_simulation_viewer() -> dict[str, bool]:
    """Launch native interactive 3D desktop simulation viewer."""
    try:
        launched = await robotics_bridge.launch_viewer()
        return {"launched": launched}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/viewer/close")
async def close_simulation_viewer() -> dict[str, bool]:
    """Close native interactive desktop viewer window."""
    try:
        closed = await robotics_bridge.close_viewer()
        return {"closed": closed}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
