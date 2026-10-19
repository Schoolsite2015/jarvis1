"""Tests for API health and status endpoints."""

import pytest
from httpx import ASGITransport, AsyncClient

from backend.api.app import app


@pytest.mark.asyncio
async def test_health_endpoint():
    """Verify that /health returns 200 OK and expected structure."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_status_endpoint():
    """Verify that /status returns subsystem readiness information."""
    from backend.core.config import get_settings

    token = get_settings().security.session_token
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/status", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ready"
        assert "subsystems" in data
        assert "server" in data["subsystems"]
        assert "brain" in data["subsystems"]
        assert "security" in data["subsystems"]
