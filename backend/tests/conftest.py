"""Global pytest test fixtures and environment configuration."""

import os
import uuid
from pathlib import Path

import pytest

# Collection-time isolation also protects direct pytest invocations. Singletons are
# imported during collection, before ordinary fixtures can redirect their stores.
_test_root = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "JARVIS/test-runs" / uuid.uuid4().hex
os.environ.setdefault("JARVIS_DATA_DIR", str(_test_root / "data"))
os.environ.setdefault("JARVIS_SECRETS_DIR", str(_test_root / "secrets"))


@pytest.fixture(autouse=True)
def enable_test_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enable JARVIS_TEST_MODE by default across test suites.

    Allows TestClient to send Host: testserver and Host: test.
    Production mode validation tests can explicitly delete this variable to verify
    that production rejects test hosts.
    """
    monkeypatch.setenv("JARVIS_TEST_MODE", "1")


@pytest.fixture(autouse=True)
def reset_failed_auth_test_state():
    """Unauthenticated-route tests must not consume another test's failure budget."""
    from backend.security.auth import rate_limiter

    rate_limiter._failures.clear()
    yield
    rate_limiter._failures.clear()


@pytest.fixture(autouse=True)
def reset_operator_state():
    """Ensure singleton operator engine does not leak state across tests."""
    from backend.operator.engine import operator_engine

    operator_engine.pending_clarification = None
    yield
    operator_engine.pending_clarification = None
