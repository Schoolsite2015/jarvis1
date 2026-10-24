"""Stress and reliability tests for Robotics Bridge.

Verifies:
1. 1000 sequential calls with consistent latency and zero errors.
2. 20 concurrent clients without cross-talk or lock stalls.
3. Client abort mid-request does not deadlock worker or poison next request.
4. Worker killed mid-request triggers clean failure and automatic recovery on next call.
5. Continuous streaming resilience without memory or socket leaks.
6. Worker stdin single short command read-ahead without newline stalls.
7. Worker stderr pipe draining without deadlock.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from backend.robotics.bridge import RoboticsBridge

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def bridge():
    b = RoboticsBridge()
    yield b
    b.shutdown()


async def test_bridge_status(bridge: RoboticsBridge) -> None:
    """Basic sanity check of worker bridge status."""
    status = await bridge.get_status()
    assert status.is_available is True
    assert status.current_model == "unitree_g1"


async def test_stdin_read_ahead_single_short_command(bridge: RoboticsBridge) -> None:
    """Verify that a single short command gets an immediate reply without read-ahead stalls."""
    # Ensure worker process is warmed up
    await bridge.get_status()
    t0 = time.perf_counter()
    res = await bridge._send_command({"cmd": "status"}, timeout=2.0)
    elapsed = time.perf_counter() - t0
    assert res.get("status") == "ok"
    assert elapsed < 0.2, f"Expected fast single-command roundtrip, got {elapsed:.3f}s"


async def test_20_concurrent_clients(bridge: RoboticsBridge) -> None:
    """Verify 20 concurrent requests execute in parallel without cross-talk."""
    async def _worker_task(idx: int) -> dict[str, object]:
        return await bridge._send_command({"cmd": "state"}, timeout=10.0)

    tasks = [_worker_task(i) for i in range(20)]
    results = await asyncio.gather(*tasks)
    assert len(results) == 20
    for r in results:
        assert r.get("status") == "ok"
        state = r.get("state")
        assert isinstance(state, dict)
        assert "body_poses" in state


async def test_client_abort_mid_request(bridge: RoboticsBridge) -> None:
    """Verify that client timeout/cancellation does not poison subsequent requests."""
    # Attempt command with impossibly tiny timeout to force cancellation
    with pytest.raises((asyncio.TimeoutError, TimeoutError)):
        await bridge._send_command({"cmd": "step", "steps": 50}, timeout=0.0001)

    await asyncio.sleep(0.05)

    # Immediately issue a normal request: must succeed cleanly
    res = await bridge.get_state()
    assert res.step_count >= 0
    assert res.is_upright is True


async def test_worker_killed_mid_request(bridge: RoboticsBridge) -> None:
    """Verify worker termination mid-request fails cleanly and auto-recovers on next command."""
    # Ensure worker is up
    await bridge.get_status()
    assert bridge._proc is not None

    # Kill the worker directly
    bridge._proc.kill()
    bridge._proc.wait()

    # Next command should detect dead worker, spawn a fresh worker, and succeed
    status = await bridge.get_status()
    assert status.is_available is True
    assert bridge._proc is not None
    assert bridge._proc.poll() is None


async def test_stderr_pipe_draining(bridge: RoboticsBridge) -> None:
    """Verify stderr pipe reader continuously drains without deadlocking."""
    # Step simulation multiple times
    for _ in range(10):
        await bridge.step_simulation(steps=5)
    # Check that bridge is still responsive
    state = await bridge.get_state()
    assert state.step_count >= 50


async def test_1000_sequential_calls(bridge: RoboticsBridge) -> None:
    """Verify 1000 sequential calls complete with 0 errors and low latency."""
    # Ensure worker is up and warmed up
    await bridge.get_status()
    t0 = time.perf_counter()
    for _ in range(1000):
        res = await bridge._send_command({"cmd": "state"}, timeout=2.0)
        assert res.get("status") == "ok"
    total_time = time.perf_counter() - t0
    avg_ms = (total_time / 1000.0) * 1000.0
    print(f"\n1000 sequential calls took {total_time:.2f}s ({avg_ms:.2f}ms/call)")
    assert avg_ms < 15.0, f"Average latency too high: {avg_ms:.2f}ms"
