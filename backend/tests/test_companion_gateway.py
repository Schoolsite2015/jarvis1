"""Gateway unit and mocked proxy integration tests, not phone Wi-Fi evidence."""

import asyncio
import ctypes
import json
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


def test_startup_preference_is_exact_snapshotted_and_keeps_identity(tmp_path, monkeypatch):
    import backend.companion_gateway as gateway

    monkeypatch.setattr(gateway, "identity_directory", lambda: tmp_path)
    prepare_identity("192.168.31.31")
    before = {name: (tmp_path / name).read_bytes() for name in ("private.pem", "certificate.pem", "connection.json")}
    current = gateway.startup_configuration()
    assert (tmp_path / "connection.json").read_bytes() == before["connection.json"]
    changed = gateway.configure_startup(True, current)
    assert changed == {**current, "start_with_jarvis": True}
    assert [path.read_bytes() for path in tmp_path.glob("*.startup-backup.json")] == [before["connection.json"]]
    for name in ("private.pem", "certificate.pem"):
        assert (tmp_path / name).read_bytes() == before[name]
    with pytest.raises(ValueError, match="changed after review"):
        gateway.configure_startup(False, current)
    assert gateway.startup_configuration()["start_with_jarvis"] is True
    gateway.configure_startup(False, changed)
    assert gateway.startup_configuration() == current


def test_startup_rejects_changed_manifest_without_replacing_identity(tmp_path, monkeypatch):
    import backend.companion_gateway as gateway

    monkeypatch.setattr(gateway, "identity_directory", lambda: tmp_path)
    info = prepare_identity("192.168.31.31")
    certificate = (tmp_path / "certificate.pem").read_bytes()
    (tmp_path / "connection.json").write_text(json.dumps({**info, "fingerprint": "0" * 64}))
    with pytest.raises(ValueError, match="identity changed"):
        gateway.startup_configuration()
    assert (tmp_path / "certificate.pem").read_bytes() == certificate


def test_startup_route_requires_owner_exact_single_use_approval(tmp_path, monkeypatch):
    import backend.companion_gateway as gateway
    from backend.security.auth import rate_limiter
    from backend.security.confirmation import confirmation_broker

    monkeypatch.setattr(gateway, "identity_directory", lambda: tmp_path)
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    prepare_identity("192.168.31.31")
    original = (tmp_path / "connection.json").read_bytes()
    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    rate_limiter._failures.clear()
    path = "/companion/network/startup"
    assert client.post(path, json={"enabled": True}).status_code == 401
    assert client.post(path, json={"enabled": True}, headers={"Authorization": "Bearer jarvis-device-" + "a" * 43}).status_code == 401
    client.headers["Authorization"] = "Bearer " + get_settings().security.session_token
    preview = client.post(path, json={"enabled": True}).json()
    assert preview["requires_confirmation"]
    assert "192.168.31.31:8443" in preview["preview"]
    assert gateway.startup_configuration()["fingerprint"] in preview["preview"]
    assert (tmp_path / "connection.json").read_bytes() == original
    ticket = preview["approval_id"]
    assert client.post(path, json={"enabled": True, "approval_id": ticket}).status_code == 403
    confirmation_broker.resolve_decision(ticket, "approve")
    assert client.post(path, json={"enabled": False, "approval_id": ticket}).status_code == 403
    result = client.post(path, json={"enabled": True, "approval_id": ticket})
    assert result.status_code == 200, result.text
    assert result.json()["takes_effect"] == "next_desktop_launch"
    assert gateway.startup_configuration()["start_with_jarvis"] is True
    assert client.post(path, json={"enabled": True, "approval_id": ticket}).status_code == 403
    assert client.post(path, json={"enabled": "false"}).status_code == 422
    assert "POST " + path in (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    monkeypatch.setattr(get_settings().security, "kill_switch_active", True)
    assert client.post(path, json={"enabled": False}).status_code == 423
    rate_limiter._failures.clear()


def test_startup_approval_is_invalidated_by_an_independent_preference_change(tmp_path, monkeypatch):
    import backend.companion_gateway as gateway
    from backend.security.confirmation import confirmation_broker

    monkeypatch.setattr(gateway, "identity_directory", lambda: tmp_path)
    monkeypatch.setattr(get_settings().security, "kill_switch_active", False)
    prepare_identity("192.168.31.31")
    client = TestClient(create_app(), base_url="http://127.0.0.1:8000")
    client.headers["Authorization"] = "Bearer " + get_settings().security.session_token
    path = "/companion/network/startup"
    preview = client.post(path, json={"enabled": True}).json()
    confirmation_broker.resolve_decision(preview["approval_id"], "approve")
    gateway.configure_startup(True, gateway.startup_configuration())
    snapshots = len(list(tmp_path.glob("*.startup-backup.json")))
    assert client.post(path, json={"enabled": True, "approval_id": preview["approval_id"]}).status_code == 403
    assert len(list(tmp_path.glob("*.startup-backup.json"))) == snapshots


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
        "/companion/network/startup",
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


def test_lifespan_pool_closes_and_never_shares_cookie_or_authorization_state():
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(200, json={"scope": "chat_only"}, headers={"Set-Cookie": "device_state=fixture; Path=/"})

    app = create_gateway("192.168.31.31", transport=httpx.MockTransport(reply))
    with TestClient(app, base_url="https://192.168.31.31:8443", client=("192.168.31.140", 50000)) as gateway:
        pool = app.state.upstream_client
        for letter in ("a", "b"):
            response = gateway.get("/companion/device/status", headers={"Authorization": "Bearer jarvis-device-" + letter * 43, "Cookie": "do_not_forward=fixture"})
            assert response.status_code == 200 and "set-cookie" not in response.headers
            assert app.state.upstream_client is pool and not pool.is_closed
        assert not list(pool.cookies.jar)
    assert pool.is_closed
    assert [request.headers["authorization"] for request in requests] == ["Bearer jarvis-device-" + letter * 43 for letter in ("a", "b")]
    assert all("cookie" not in request.headers for request in requests)


def test_control_forward_deadline_fails_closed_without_retry(monkeypatch):
    import backend.companion_gateway as module

    calls = []

    async def delayed(request):
        calls.append(request)
        await asyncio.sleep(1)
        return httpx.Response(200, json={"active": True})

    monkeypatch.setattr(module, "CONTROL_FORWARD_TIMEOUT_SECONDS", 0.03)
    app = create_gateway("192.168.31.31", transport=httpx.MockTransport(delayed))
    with TestClient(app, base_url="https://192.168.31.31:8443", client=("192.168.31.140", 50000)) as gateway:
        response = gateway.post("/companion/device/control/poll", headers={"Authorization": "Bearer jarvis-device-" + "a" * 43}, json={"session_id": "fixture", "ready": True})
    assert response.status_code == 503 and "timed out" in response.json()["detail"]
    assert len(calls) == 1


def test_chat_does_not_inherit_short_control_timeout(monkeypatch):
    import backend.companion_gateway as module

    async def delayed(request):
        await asyncio.sleep(0.03)
        return httpx.Response(200, json={"text": "Isolated chat fixture"})

    monkeypatch.setattr(module, "CONTROL_FORWARD_TIMEOUT_SECONDS", 0.01)
    app = create_gateway("192.168.31.31", transport=httpx.MockTransport(delayed))
    with TestClient(app, base_url="https://192.168.31.31:8443", client=("192.168.31.140", 50000)) as gateway:
        response = gateway.post("/companion/device/chat", headers={"Authorization": "Bearer jarvis-device-" + "a" * 43}, json={"text": "Fixture request"})
    assert response.status_code == 200
