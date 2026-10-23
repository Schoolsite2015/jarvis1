"""Comprehensive authentication, host/origin allowlist, and route security tests."""

import pytest
from fastapi.testclient import TestClient
from starlette.routing import Route
from starlette.websockets import WebSocketDisconnect

from backend.api.app import create_app
from backend.core.config import get_settings
from backend.security.auth import (
    KNOWN_WEAK_OR_DEFAULT_TOKENS,
    FailedAuthRateLimiter,
    rate_limiter,
    validate_token_strength,
)


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Reset rate limiter state before and after each test."""
    rate_limiter._failures.clear()
    yield
    rate_limiter._failures.clear()


@pytest.fixture
def auth_client(monkeypatch: pytest.MonkeyPatch):
    """Create test client with a known valid test session token."""
    monkeypatch.setenv("JARVIS_TEST_MODE", "1")
    settings = get_settings()
    original_token = settings.security.session_token
    # 43 chars urlsafe
    test_token = "test_valid_secure_session_token_32bytes_long!"
    settings.security.session_token = test_token

    app = create_app()
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    client.valid_token = test_token  # type: ignore[attr-defined]
    yield client

    settings.security.session_token = original_token


def test_unauthenticated_request_rejected_on_all_routes(auth_client):
    """Every registered HTTP route (except /health) MUST return 401 when unauthenticated.

    Iterates automatically over app.routes to prevent route additions without auth.
    """
    app = auth_client.app
    http_routes = []

    for route in app.routes:
        if isinstance(route, Route):
            # Exclude OpenAPI/docs if any, and /health
            path = route.path
            if path in ("/health", "/docs", "/openapi.json", "/redoc"):
                continue
            if route.methods is not None:
                for method in route.methods:
                    if method != "OPTIONS":
                        http_routes.append((method, path))

    assert len(http_routes) > 0, "Expected registered HTTP routes"

    for method, path in http_routes:
        rate_limiter._failures.clear()
        # Replace path parameters like {task_id} with dummy values
        test_path = (
            path.replace("{task_id}", "dummy_task_id")
            .replace("{category}", "dummy_cat")
            .replace("{key}", "dummy_key")
        )
        # Request without Authorization header
        response = auth_client.request(
            method,
            test_path,
            headers={"Host": "127.0.0.1:8000"},
            json={"dummy": "data"} if method in ("POST", "PUT", "PATCH") else None,
        )
        assert response.status_code == 401, (
            f"Route {method} {test_path} allowed unauthenticated access (status: {response.status_code})! "
            f"Every route except /health must require authentication."
        )


def test_health_check_unauthenticated(auth_client):
    """The /health route must be accessible without authentication."""
    resp = auth_client.get("/health", headers={"Host": "127.0.0.1:8000"})
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_status_endpoint_requires_auth(auth_client):
    """The /status route leaks system information and MUST require auth."""
    unauth_resp = auth_client.get("/status", headers={"Host": "127.0.0.1:8000"})
    assert unauth_resp.status_code == 401

    auth_resp = auth_client.get(
        "/status",
        headers={
            "Host": "127.0.0.1:8000",
            "Authorization": f"Bearer {auth_client.valid_token}",
        },
    )
    assert auth_resp.status_code == 200


def test_wrong_token_returns_401(auth_client):
    """Requests with an invalid Bearer token return 401."""
    resp = auth_client.get(
        "/status",
        headers={
            "Host": "127.0.0.1:8000",
            "Authorization": "Bearer invalid_incorrect_token_value_here",
        },
    )
    assert resp.status_code == 401
    assert "Unauthorized" in resp.text


def test_bad_origin_returns_403(auth_client):
    """Requests with untrusted Origin header return 403 Forbidden."""
    resp = auth_client.get(
        "/status",
        headers={
            "Host": "127.0.0.1:8000",
            "Origin": "http://evil-attacker.com",
            "Authorization": f"Bearer {auth_client.valid_token}",
        },
    )
    assert resp.status_code == 403
    assert "Forbidden Origin" in resp.json()["detail"]


def test_bad_host_returns_400(auth_client):
    """Requests with invalid Host header (DNS rebinding) return 400 Bad Request."""
    resp = auth_client.get(
        "/status",
        headers={
            "Host": "evil-rebind.com:8000",
            "Authorization": f"Bearer {auth_client.valid_token}",
        },
    )
    assert resp.status_code == 400
    assert "Invalid or forbidden Host" in resp.json()["detail"]


def test_text_plain_post_rejected_with_415(auth_client):
    """POST requests with text/plain Content-Type must be rejected with 415."""
    resp = auth_client.post(
        "/tools/execute",
        headers={
            "Host": "127.0.0.1:8000",
            "Authorization": f"Bearer {auth_client.valid_token}",
            "Content-Type": "text/plain",
        },
        content="malicious_string_payload",
    )
    assert resp.status_code == 415
    assert "Unsupported Media Type" in resp.json()["detail"]


def test_multipart_rejected_on_non_upload_routes(auth_client):
    """POST requests with multipart/form-data on non-upload routes must return 415."""
    resp = auth_client.post(
        "/tools/execute",
        headers={
            "Host": "127.0.0.1:8000",
            "Authorization": f"Bearer {auth_client.valid_token}",
            "Content-Type": "multipart/form-data; boundary=----WebKitFormBoundary7MA4YWxkTrZu0gW",
        },
        content=b'------WebKitFormBoundary7MA4YWxkTrZu0gW\r\nContent-Disposition: form-data; name="dummy"\r\n\r\ntest\r\n------WebKitFormBoundary7MA4YWxkTrZu0gW--\r\n',
    )
    assert resp.status_code == 415
    assert "restricted to allowlisted upload endpoints" in resp.json()["detail"]


def test_production_mode_rejects_testserver_and_test_host(
    auth_client, monkeypatch: pytest.MonkeyPatch
):
    """In production mode (JARVIS_TEST_MODE != 1), 'testserver' and 'test' are strictly rejected."""
    monkeypatch.delenv("JARVIS_TEST_MODE", raising=False)

    # 1. Host: testserver must return 400
    resp1 = auth_client.get(
        "/status",
        headers={
            "Host": "testserver",
            "Authorization": f"Bearer {auth_client.valid_token}",
        },
    )
    assert resp1.status_code == 400
    assert "Invalid or forbidden Host header" in resp1.json()["detail"]

    # 2. Host: test must return 400
    resp2 = auth_client.get(
        "/status",
        headers={
            "Host": "test",
            "Authorization": f"Bearer {auth_client.valid_token}",
        },
    )
    assert resp2.status_code == 400
    assert "Invalid or forbidden Host header" in resp2.json()["detail"]


def test_rate_limiter():
    """Rate limiter tracks failures per IP and limits after max attempts."""
    limiter = FailedAuthRateLimiter(max_attempts=3, window_seconds=10)
    ip = "192.168.1.100"
    assert not limiter.is_rate_limited(ip)
    limiter.record_failure(ip)
    assert not limiter.is_rate_limited(ip)
    limiter.record_failure(ip)
    assert not limiter.is_rate_limited(ip)
    limiter.record_failure(ip)
    assert limiter.is_rate_limited(ip)


def test_token_strength_validation():
    """Startup refuses tokens that are too short or known default strings."""
    # Too short (<32 chars)
    with pytest.raises(ValueError, match="at least 32 characters"):
        validate_token_strength("short_token")

    # Known defaults
    for weak_token in KNOWN_WEAK_OR_DEFAULT_TOKENS:
        with pytest.raises(ValueError, match="known default or weak"):
            validate_token_strength(weak_token)

    # Valid token passes
    validate_token_strength("a" * 32)
    validate_token_strength("a" * 64)


def test_websocket_auth_rejection(auth_client):
    """WebSocket connection without token or with weak token is closed with 1008."""
    # No auth header, and invalid first message
    with pytest.raises(WebSocketDisconnect), auth_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "ping"})
        # Should be disconnected/closed
        ws.receive_json()

    # Wrong token in first message
    with pytest.raises(WebSocketDisconnect), auth_client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "authenticate", "token": "wrong_token_here"})
        ws.receive_json()

    # Known weak default token
    with pytest.raises(WebSocketDisconnect), auth_client.websocket_connect("/ws") as ws:
        ws.send_json(
            {"type": "authenticate", "token": "local-dev-session-token-change-in-production"}
        )
        ws.receive_json()


def test_twenty_bad_tokens_followed_by_valid_token_succeeds(auth_client):
    """20 bad-token requests get rate limited (401/429), but subsequent valid token succeeds."""
    headers_bad = {
        "Host": "127.0.0.1:8000",
        "Authorization": "Bearer totally_invalid_attacker_token_value_32chars",
    }
    # 20 bad token attempts
    for _ in range(20):
        resp_bad = auth_client.get("/status", headers=headers_bad)
        assert resp_bad.status_code in (401, 429)

    # Legitimate HUD request presenting valid token immediately succeeds
    headers_good = {
        "Host": "127.0.0.1:8000",
        "Authorization": f"Bearer {auth_client.valid_token}",
    }
    resp_good = auth_client.get("/status", headers=headers_good)
    assert resp_good.status_code == 200
    assert resp_good.json()["status"] == "ready"


def test_test_mode_raises_outside_pytest(monkeypatch):
    """is_test_mode() raises RuntimeError if JARVIS_TEST_MODE=1 is set outside pytest."""
    monkeypatch.setenv("JARVIS_TEST_MODE", "1")
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)

    import sys

    from backend.security.auth import is_test_mode

    # Temporarily hide pytest from sys.modules
    pytest_mod = sys.modules.pop("pytest", None)
    try:
        with pytest.raises(RuntimeError, match="strictly prohibited outside pytest"):
            is_test_mode()
    finally:
        if pytest_mod:
            sys.modules["pytest"] = pytest_mod
