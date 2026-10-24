"""Regression tests ensuring the default robotics model is Unitree G1 (unitree_g1).

Prevents regression to the MuJoCo toy humanoid model.
"""

from __future__ import annotations

import pytest

from backend.robotics.bridge import RoboticsBridge
from backend.robotics.models import RoboticsStatusResponse, SimulationResetRequest


def test_models_schema_defaults_to_unitree_g1() -> None:
    """Ensure API schemas default model_name to unitree_g1."""
    reset_req = SimulationResetRequest()
    assert reset_req.model_name == "unitree_g1"

    status_resp = RoboticsStatusResponse(
        is_available=True,
        python_path="test",
        robotics_root="test",
    )
    assert status_resp.current_model == "unitree_g1"


@pytest.mark.asyncio
async def test_bridge_defaults_to_unitree_g1() -> None:
    """Ensure running bridge worker reports unitree_g1 as current model."""
    bridge = RoboticsBridge()
    try:
        status = await bridge.get_status()
        assert status.current_model == "unitree_g1"
    finally:
        bridge.shutdown()
