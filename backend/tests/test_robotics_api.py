"""Integration tests for the JARVIS Robotics API endpoints."""

import os
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from backend.api.app import create_app
from backend.robotics.bridge import robotics_bridge
from backend.security.auth import get_or_create_session_token


@pytest_asyncio.fixture
async def authenticated_client() -> AsyncGenerator[AsyncClient, None]:
    """Provide an authenticated AsyncClient with valid session token headers."""
    os.environ["JARVIS_TEST_MODE"] = "1"
    token = get_or_create_session_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "Origin": "http://127.0.0.1:5173",
        "Host": "127.0.0.1:8000",
        "Content-Type": "application/json",
    }
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://127.0.0.1:8000", headers=headers
    ) as ac:
        yield ac

    robotics_bridge.shutdown()


@pytest.mark.asyncio
async def test_robotics_status_endpoint(authenticated_client: AsyncClient) -> None:
    res = await authenticated_client.get("/robotics/status")
    assert res.status_code == 200
    data = res.json()
    assert data["is_available"] is True
    assert "3.17" in data["mujoco_version"]
    assert data["current_model"] in ("humanoid", "unitree_g1")


@pytest.mark.asyncio
async def test_robotics_list_models(authenticated_client: AsyncClient) -> None:
    res = await authenticated_client.get("/robotics/models")
    assert res.status_code == 200
    models = res.json()
    names = [m["name"] for m in models]
    assert "humanoid" in names
    assert "test_humanoid" in names


@pytest.mark.asyncio
async def test_robotics_inspect_model(authenticated_client: AsyncClient) -> None:
    res = await authenticated_client.get("/robotics/models/humanoid/inspect")
    assert res.status_code == 200
    data = res.json()
    assert data["nu_actuators"] == 17
    assert data["joint_count"] == 18
    assert data["is_valid_humanoid"] is True


@pytest.mark.asyncio
async def test_robotics_simulation_reset_and_step(authenticated_client: AsyncClient) -> None:
    # Reset
    reset_res = await authenticated_client.post(
        "/robotics/simulation/reset", json={"model_name": "humanoid"}
    )
    assert reset_res.status_code == 200
    state = reset_res.json()
    assert state["step_count"] == 0
    assert state["sim_time_s"] == 0.0
    assert state["is_upright"] is True

    # Step forward 5 physics steps
    step_res = await authenticated_client.post("/robotics/simulation/step", json={"steps": 5})
    assert step_res.status_code == 200
    new_state = step_res.json()
    assert new_state["step_count"] == 5
    assert new_state["sim_time_s"] > 0.0


@pytest.mark.asyncio
async def test_robotics_simulation_frame(authenticated_client: AsyncClient) -> None:
    res = await authenticated_client.get("/robotics/simulation/frame")
    assert res.status_code == 200
    data = res.json()
    assert "frame_base64" in data
    assert data["frame_base64"].startswith("data:image/png;base64,")


@pytest.mark.asyncio
async def test_robotics_unauthenticated_rejected() -> None:
    os.environ["JARVIS_TEST_MODE"] = "1"
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as ac:
        res = await ac.get("/robotics/status")
        assert res.status_code == 401
