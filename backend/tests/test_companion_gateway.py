"""Gateway unit and mocked proxy integration tests, not phone Wi-Fi evidence."""

import ctypes
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.companion_gateway import ROUTES, create_gateway, prepare_identity, private_address
from backend.core.config import get_settings


@pytest.mark.parametrize(
    "host", ["0.0.0.0", "127.0.0.1", "8.8.8.8", "169.254.1.1", "localhost", "192.168.031.31", "::1"]
)
def test_private_literal_address_required(host):
    with pytest.raises(ValueError):
        private_address(host)


def test_elevated_listener_is_rejected(monkeypatch):
    import backend.companion_gateway as gateway

    if sys.platform != "win32":
        pytest.skip("Windows elevation guard")
    monkeypatch.setattr(ctypes.windll.shell32, "IsUserAnAdmin", lambda: 1)
    with pytest.raises(PermissionError, match="Administrator"):
        gateway.gateway_server("192.168.31.31", 8443, 8000)
    monkeypatch.setattr(ctypes.windll.shell32, "IsUserAnAdmin", lambda: 0)
    assert gateway.gateway_server("192.168.31.31", 8443, 8000).config.host == "192.168.31.31"


def test_identity_is_stable_and_address_change_is_not_silent(tmp_path, monkeypatch):
    import backend.companion_gateway as gateway

    monkeypatch.setattr(gateway, "identity_directory", lambda: tmp_path)
    first = prepare_identity("192.168.31.31")
    assert first["start_with_jarvis"] is False
    prepare_identity("192.168.31.31", start_with_jarvis=True)
    assert prepare_identity("192.168.31.31")["start_with_jarvis"] is True
    assert prepare_identity("192.168.31.31")["fingerprint"] == first["fingerprint"]
    assert len(first["fingerprint"]) == 64
    with pytest.raises(ValueError, match="different PC address"):
        prepare_identity("192.168.31.32")
    (tmp_path / "private.pem").rename(tmp_path / "saved.pem")
    with pytest.raises(ValueError, match="Incomplete"):
        prepare_identity("192.168.31.31")


def test_desktop_gateway_does_not_start_without_opt_in(tmp_path, monkeypatch):
    import backend.companion_gateway as gateway

    monkeypatch.setattr(gateway, "identity_directory", lambda: tmp_path)
    managed = gateway.DesktopWifiGateway()
    managed.start(8000)
    assert managed.server is None
    prepare_identity("192.168.31.31")
    managed.start(8000)
    assert managed.server is None
    managed.stop()


def test_only_device_routes_and_credentials_cross_the_boundary():
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(200, json={"scope": "chat_only"})

    gateway = TestClient(
        create_gateway("192.168.31.31", transport=httpx.MockTransport(reply)),
        base_url="https://192.168.31.31:8443",
        client=("192.168.31.140", 50000),
    )
    device = {"Authorization": "Bearer jarvis-device-" + "a" * 43}
    assert gateway.get("/companion/device/status").status_code == 401
    assert (
        gateway.get(
            "/companion/device/status",
            headers={"Authorization": "Bearer " + get_settings().security.session_token},
        ).status_code
        == 401
    )
    for path in (
        "/status",
        "/health",
        "/tools/execute",
        "/companion/devices",
        "/companion/device/receptionist",
        "/companion/device/../devices",
    ):
        assert gateway.get(path, headers=device).status_code == 404
    for headers in (
        {**device, "Origin": "https://example.com"},
        {**device, "Host": "attacker.invalid"},
    ):
        assert gateway.get("/companion/device/status", headers=headers).status_code == 403
    assert gateway.get("/companion/device/status?token=anything", headers=device).status_code == 403
    assert gateway.get("/companion/device/%73tatus", headers=device).status_code == 403
    assert not requests
    result = gateway.get(
        "/companion/device/status",
        headers={**device, "Cookie": "private=value", "X-Forwarded-For": "8.8.8.8"},
    )
    assert result.status_code == 200 and result.json()["transport"] == "tls_wifi"
    assert (
        len(requests) == 1
        and str(requests[0].url) == "http://127.0.0.1:8000/companion/device/status"
    )
    assert "cookie" not in requests[0].headers and "x-forwarded-for" not in requests[0].headers


def test_pairing_size_content_type_and_offline_fail_closed():
    def reply(request):
        assert request.headers["authorization"] == "Bearer 123456"
        return httpx.Response(401, json={"detail": "Expired"})

    gateway = TestClient(
        create_gateway("192.168.31.31", transport=httpx.MockTransport(reply)),
        base_url="https://192.168.31.31:8443",
        client=("192.168.31.140", 50000),
    )
    auth = {"Authorization": "Bearer 123456"}
    assert gateway.post("/companion/device/enroll", headers=auth, json={}).status_code == 401
    assert (
        gateway.post(
            "/companion/device/enroll", headers={**auth, "Content-Type": "text/plain"}, content="{}"
        ).status_code
        == 415
    )
    assert (
        gateway.post(
            "/companion/device/enroll", headers=auth, json={"data": "a" * 16384}
        ).status_code
        == 413
    )

    def offline(request):
        raise httpx.ConnectError("offline")

    gateway = TestClient(
        create_gateway("192.168.31.31", transport=httpx.MockTransport(offline)),
        base_url="https://192.168.31.31:8443",
        client=("192.168.31.140", 50000),
    )
    assert (
        gateway.get(
            "/companion/device/status",
            headers={"Authorization": "Bearer jarvis-device-" + "a" * 43},
        ).status_code
        == 503
    )


def test_network_route_requires_desktop_auth_and_matrix(monkeypatch):
    import backend.api.companion_network as network

    monkeypatch.setattr(
        network, "network_status", lambda: {"configured": False, "listening": False}
    )
    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    assert client.get("/companion/network").status_code == 401
    assert (
        client.get(
            "/companion/network", headers={"Authorization": "Bearer jarvis-device-" + "a" * 43}
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/companion/network",
            headers={"Authorization": "Bearer " + get_settings().security.session_token},
        ).json()["listening"]
        is False
    )
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(
        encoding="utf-8"
    )
    assert "GET /companion/network" in matrix
    for method, path in ROUTES:
        assert f"{method} {path}" in matrix


def test_responses_are_bounded_and_redirects_not_forwarded():
    for response in (
        httpx.Response(302, headers={"Location": "https://attacker.invalid"}),
        httpx.Response(200, content=b"a" * 131073),
    ):
        gateway = TestClient(
            create_gateway(
                "192.168.31.31",
                transport=httpx.MockTransport(lambda req, selected=response: selected),
            ),
            base_url="https://192.168.31.31:8443",
            client=("192.168.31.140", 50000),
        )
        result = gateway.get(
            "/companion/device/status",
            headers={"Authorization": "Bearer jarvis-device-" + "a" * 43},
        )
        assert result.status_code == 502 and "location" not in result.headers


def test_failure_limiter():
    gateway = TestClient(
        create_gateway("192.168.31.31"),
        base_url="https://192.168.31.31:8443",
        client=("192.168.31.140", 50000),
    )
    for _ in range(10):
        assert gateway.get("/companion/device/status").status_code == 401
    assert gateway.get("/companion/device/status").status_code == 429


def test_public_peer_cannot_use_gateway():
    gateway = TestClient(
        create_gateway("192.168.31.31"),
        base_url="https://192.168.31.31:8443",
        client=("8.8.8.8", 50000),
    )
    result = gateway.get(
        "/companion/device/status", headers={"Authorization": "Bearer jarvis-device-" + "a" * 43}
    )
    assert result.status_code == 403
