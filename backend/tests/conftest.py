"""Global pytest test fixtures and environment configuration."""

import pytest


@pytest.fixture(autouse=True)
def enable_test_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enable JARVIS_TEST_MODE by default across test suites.

    Allows TestClient to send Host: testserver and Host: test.
    Production mode validation tests can explicitly delete this variable to verify
    that production rejects test hosts.
    """
    monkeypatch.setenv("JARVIS_TEST_MODE", "1")


@pytest.fixture(autouse=True)
def reset_operator_state():
    """Ensure singleton operator engine does not leak state across tests."""
    from backend.operator.engine import operator_engine

    operator_engine.pending_clarification = None
    yield
    operator_engine.pending_clarification = None
