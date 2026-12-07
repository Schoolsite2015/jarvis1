"""Opt-in TLS bridge for paired Android clients. Never exposes the desktop API."""

import argparse
import asyncio
import contextlib
import ctypes
import hashlib
import ipaddress
import json
import re
import socket
import ssl
import sys
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from http.cookiejar import CookieJar, DefaultCookiePolicy
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.core.config import get_settings, is_onedrive_path
from backend.core.logging import get_logger
from backend.security.auth import FailedAuthRateLimiter, set_user_only_file_permissions

ROUTES = {
    ("POST", "/companion/device/enroll"),
    ("GET", "/companion/device/status"),
    ("POST", "/companion/device/chat"),
    ("POST", "/companion/device/control/poll"),
}
MAX_BODY = 16384
CONTROL_FORWARD_TIMEOUT_SECONDS = 4.0
logger = get_logger("companion.gateway")
_identity_lock = threading.RLock()


class _RejectCookies(DefaultCookiePolicy):
    """Pooling must not introduce cross-device cookie state."""

    def set_ok(self, cookie: Any, request: Any) -> bool:
        return False

    def return_ok(self, cookie: Any, request: Any) -> bool:
        return False


def private_address(host: str) -> ipaddress.IPv4Address:
    address = ipaddress.IPv4Address(host)
    if not any(
        address in ipaddress.IPv4Network(block)
        for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("Wi-Fi gateway requires a specific RFC1918 IPv4 address")
    return address


def require_standard_user() -> None:
    if sys.platform == "win32" and ctypes.windll.shell32.IsUserAnAdmin():
        raise PermissionError(
            "Start JARVIS from your normal Windows desktop, without Administrator privileges"
        )


def identity_directory() -> Path:
    directory = get_settings().paths.secrets_dir / "companion-wifi"
    if is_onedrive_path(directory):
        raise ValueError("Wi-Fi identity cannot be stored in OneDrive")
    return directory


def prepare_identity(
    host: str, port: int = 8443, *, start_with_jarvis: bool | None = None
) -> dict[str, Any]:
    """Keep the identity stable across restarts; never silently rotate a trusted pin."""
    address = private_address(host)
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid Wi-Fi port")
    directory = identity_directory()
    directory.mkdir(parents=True, exist_ok=True)
    key_path, cert_path = directory / "private.pem", directory / "certificate.pem"
    if key_path.exists() != cert_path.exists():
        raise ValueError("Incomplete Wi-Fi identity; restore the matching certificate and key")
    if not cert_path.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "JARVIS private companion")])
        now = datetime.now(UTC)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(address)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256())
        )
        # Exclusive files prevent accidental replacement of an already paired identity.
        with key_path.open("xb") as output:
            output.write(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
        set_user_only_file_permissions(key_path)
        with cert_path.open("xb") as output:
            output.write(cert.public_bytes(serialization.Encoding.PEM))
    cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
    cert.public_key()  # Parse the certificate before publishing its identity.
    if address not in cert.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value.get_values_for_type(x509.IPAddress):
        raise ValueError(
            "This identity belongs to a different PC address; do not silently replace the phone's pin"
        )
    if cert.not_valid_after_utc <= datetime.now(UTC):
        raise ValueError("Wi-Fi certificate expired; a reviewed identity renewal is required")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_path, key_path)  # Also verifies that the private key matches.
    info = {
        "host": host,
        "port": port,
        "url": f"https://{host}:{port}",
        "fingerprint": cert.fingerprint(hashes.SHA256()).hex(),
        "expires_at": cert.not_valid_after_utc.isoformat(),
    }
    manifest = directory / "connection.json"
    previous = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    info["start_with_jarvis"] = (
        previous.get("start_with_jarvis", False) if start_with_jarvis is None else start_with_jarvis
    )
    encoded = json.dumps(info, indent=2)
    if manifest.exists() and manifest.read_text(encoding="utf-8") != encoded:
        snapshot = directory / (
            "connection-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f") + ".backup.json"
        )
        snapshot.write_bytes(manifest.read_bytes())
    manifest.write_text(encoded, encoding="utf-8")
    return info


def network_status() -> dict[str, Any]:
    path = identity_directory() / "connection.json"
    if not path.exists():
        return {"configured": False, "listening": False}
    info: dict[str, Any] = {}
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
        private_address(info["host"])
        context = ssl.create_default_context(cafile=str(path.parent / "certificate.pem"))
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        listening = False
        with (
            socket.create_connection((info["host"], info["port"]), timeout=0.6) as connection,
            context.wrap_socket(connection, server_hostname=info["host"]) as secure,
        ):
            listening = (
                hashlib.sha256(secure.getpeercert(binary_form=True) or b"").hexdigest()
                == info["fingerprint"]
            )
        return {"configured": True, "listening": listening, **info}
    except (OSError, ssl.SSLError):
        return {"configured": True, "listening": False, **info}
    except (ValueError, KeyError):
        return {"configured": False, "listening": False, "error": "Wi-Fi identity unavailable"}


def startup_configuration() -> dict[str, Any]:
    """Read and validate the existing identity without creating or modifying files."""
    directory = identity_directory()
    info = json.loads((directory / "connection.json").read_text(encoding="utf-8"))
    address = private_address(info["host"])
    if type(info["port"]) is not int or not 1024 <= info["port"] <= 65535:
        raise ValueError("Invalid Wi-Fi port")
    if type(info.get("start_with_jarvis", False)) is not bool:
        raise ValueError("Invalid Wi-Fi startup preference")
    cert = x509.load_pem_x509_certificate((directory / "certificate.pem").read_bytes())
    fingerprint = cert.fingerprint(hashes.SHA256()).hex()
    if info["fingerprint"] != fingerprint or info["url"] != f"https://{address}:{info['port']}":
        raise ValueError("Wi-Fi connection identity changed; review the connection first")
    if address not in cert.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value.get_values_for_type(x509.IPAddress):
        raise ValueError("Wi-Fi certificate does not match this PC address")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory / "certificate.pem", directory / "private.pem")
    return {
        "host": str(address),
        "port": info["port"],
        "fingerprint": fingerprint,
        "expires_at": cert.not_valid_after_utc.isoformat(),
        "start_with_jarvis": info.get("start_with_jarvis", False),
    }


def configure_startup(enabled: bool, expected: dict[str, Any]) -> dict[str, Any]:
    """Apply only a broker-approved preference to the same existing identity."""
    with _identity_lock:
        current = startup_configuration()
        if current != expected:
            raise ValueError("Wi-Fi settings changed after review; review again")
        if enabled and datetime.fromisoformat(current["expires_at"]) <= datetime.now(UTC):
            raise ValueError("Wi-Fi certificate expired; renew its identity before enabling startup")
        path = identity_directory() / "connection.json"
        original = path.read_bytes()
        updated = {**json.loads(original), "start_with_jarvis": enabled}
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        snapshot = path.with_name(f"connection-{stamp}.startup-backup.json")
        with snapshot.open("xb") as output:
            output.write(original)
        staged = path.with_name(f"connection-{uuid.uuid4().hex}.pending.json")
        with staged.open("x", encoding="utf-8") as output:
            output.write(json.dumps(updated, indent=2))
        staged.replace(path)
        verified = startup_configuration()
        if verified != {**current, "start_with_jarvis": enabled}:
            raise RuntimeError("Wi-Fi startup preference could not be verified")
        return verified


def create_gateway(
    host: str,
    port: int = 8443,
    *,
    backend_port: int = 8000,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    private_address(host)
    limiter = FailedAuthRateLimiter(max_attempts=10)
    slots = asyncio.Semaphore(4)
    pooled: httpx.AsyncClient | None = None

    def make_client() -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=transport, trust_env=False, follow_redirects=False, timeout=150,
            cookies=CookieJar(policy=_RejectCookies()),
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4, keepalive_expiry=15),
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        nonlocal pooled
        async with make_client() as client:
            pooled = client
            app.state.upstream_client = client
            try:
                yield
            finally:
                pooled = None

    @asynccontextmanager
    async def backend_client() -> AsyncIterator[httpx.AsyncClient]:
        # Uvicorn uses the lifespan pool. ASGI callers without lifespan still get
        # a correctly closed request-local client, without background resources.
        current = pooled
        if current is not None:
            yield current
        else:
            async with make_client() as client:
                yield client

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.api_route(
        "/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
    )
    async def forward(request: Request, path: str) -> JSONResponse:
        def error(status: int, detail: str) -> JSONResponse:
            return JSONResponse({"detail": detail}, status_code=status)

        # No browser access, redirects, alternate Host, query tokens, or arbitrary proxy targets.
        if request.headers.get("host") != f"{host}:{port}" or request.headers.get("origin"):
            return error(403, "Native paired clients only")
        if request.url.query or request.scope.get("raw_path") != request.url.path.encode(
            "ascii", errors="replace"
        ):
            return error(403, "Noncanonical route")
        if (request.method, request.url.path) not in ROUTES:
            return error(404, "Route unavailable on the companion gateway")
        peer = request.client.host if request.client else "unknown"
        try:
            private_address(peer)
        except ValueError:
            return error(403, "Private network clients only")
        if limiter.is_rate_limited(peer):
            return error(429, "Too many failed requests; wait one minute")
        authorization = request.headers.get("authorization", "")
        token = authorization.removeprefix("Bearer ")
        pattern = r"[0-9]{6}" if path.endswith("/enroll") else r"jarvis-device-[A-Za-z0-9_-]{43}"
        if not authorization.startswith("Bearer ") or not re.fullmatch(pattern, token):
            limiter.record_failure(peer)
            return error(401, "Device credential required")
        if (
            request.method == "POST"
            and request.headers.get("content-type", "").split(";")[0] != "application/json"
        ):
            return error(415, "JSON required")
        body = bytearray()
        try:
            async with asyncio.timeout(5):
                async for chunk in request.stream():
                    body.extend(chunk)
                    if len(body) > MAX_BODY:
                        return error(413, "Request exceeds size limit")
        except TimeoutError:
            return error(408, "Request timed out")
        if slots.locked():
            return error(429, "Companion is busy")
        control = request.url.path.endswith("/control/poll")
        started = time.monotonic()
        try:
            async with (
                slots,
                asyncio.timeout(CONTROL_FORWARD_TIMEOUT_SECONDS if control else 150),
                backend_client() as client,
                client.stream(
                    request.method,
                    f"http://127.0.0.1:{backend_port}{request.url.path}",
                    headers={"Authorization": authorization, "Content-Type": "application/json"},
                    content=bytes(body),
                    timeout=httpx.Timeout(3, connect=1, write=1, pool=0.5) if control else 150,
                ) as reply,
            ):
                content = bytearray()
                async for chunk in reply.aiter_bytes():
                    content.extend(chunk)
                    if len(content) > 131072:
                        return error(502, "Desktop reply exceeds size limit")
                if reply.status_code == 401:
                    limiter.record_failure(peer)
                if reply.status_code not in {200, 400, 401, 403, 409, 422, 423, 429, 503}:
                    return error(502, "Desktop request unavailable")
                data = json.loads(content)
                if not isinstance(data, dict):
                    return error(502, "Unexpected desktop reply")
                if request.url.path.endswith("/status") and reply.status_code == 200:
                    data["transport"] = "tls_wifi"
                return JSONResponse(
                    data, status_code=reply.status_code, headers={"Cache-Control": "no-store"}
                )
        except (httpx.TimeoutException, TimeoutError):
            logger.warning("Companion forwarding timeout: control=%s elapsed=%.3fs", control, time.monotonic()-started)
            return error(503, "Desktop control request timed out; no automatic retry. Check desktop responsiveness" if control else "Desktop request timed out")
        except (httpx.HTTPError, ValueError) as failure:
            logger.warning("Companion transport unavailable: %s elapsed=%.3fs", type(failure).__name__, time.monotonic()-started)
            return error(503, "Desktop unavailable; start JARVIS on this PC")

    return app


def gateway_server(host: str, port: int, backend_port: int) -> uvicorn.Server:
    require_standard_user()
    directory = identity_directory()
    return uvicorn.Server(
        uvicorn.Config(
            create_gateway(host, port, backend_port=backend_port),
            host=host,
            port=port,
            ssl_certfile=str(directory / "certificate.pem"),
            ssl_keyfile=str(directory / "private.pem"),
            ssl_version=ssl.PROTOCOL_TLS_SERVER,
            access_log=False,
            proxy_headers=False,
            limit_concurrency=12,
            timeout_keep_alive=5,
            timeout_graceful_shutdown=5,
        )
    )


class DesktopWifiGateway:
    """Optional gateway lifecycle, tied to JARVIS rather than Windows persistence."""

    def __init__(self) -> None:
        self.server: uvicorn.Server | None = None
        self.thread: threading.Thread | None = None

    def start(self, backend_port: int) -> None:
        manifest = identity_directory() / "connection.json"
        if not manifest.exists():
            return
        info = json.loads(manifest.read_text(encoding="utf-8"))
        if not info.get("start_with_jarvis"):
            return
        if network_status().get("listening"):
            return  # Do not take ownership of an already running, verified gateway.
        prepare_identity(info["host"], info["port"])
        self.server = gateway_server(info["host"], info["port"], backend_port)
        self.thread = threading.Thread(target=self.server.run, daemon=True, name="jarvis-wifi")
        self.thread.start()
        for _ in range(50):
            if self.server.started:
                return
            if not self.thread.is_alive():
                raise RuntimeError("Wi-Fi gateway failed to start; see desktop log")
            time.sleep(0.1)
        raise RuntimeError("Wi-Fi gateway startup timed out")

    def stop(self) -> None:
        if self.server:
            self.server.should_exit = True
        if self.thread:
            self.thread.join(timeout=8)


async def serve(host: str, port: int, backend_port: int, stop_file: Path | None = None) -> None:
    prepare_identity(host, port)
    server = gateway_server(host, port, backend_port)

    async def stop_on_input() -> None:
        if stop_file:
            while not stop_file.exists():
                await asyncio.sleep(0.2)
            server.should_exit = True
            return
        line = await asyncio.to_thread(sys.stdin.readline)
        if line.strip() == "stop" or not line:
            server.should_exit = True

    stopper = asyncio.create_task(stop_on_input())
    try:
        await server.serve()
    finally:
        stopper.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await stopper


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Private TLS companion gateway; no firewall or startup changes"
    )
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument(
        "--stop-file", type=Path, help="Owned helper stop signal under local AppData JARVIS"
    )
    parser.add_argument(
        "--start-with-jarvis",
        action="store_true",
        help="Opt in to starting this gateway with the JARVIS app; no Windows startup changes",
    )
    parser.add_argument(
        "--prepare", action="store_true", help="Create local identity only, without listening"
    )
    args = parser.parse_args()
    if args.prepare:
        print(
            json.dumps(
                prepare_identity(
                    args.host, args.port, start_with_jarvis=True if args.start_with_jarvis else None
                ),
                indent=2,
            )
        )
    else:
        if args.stop_file:
            allowed = Path.home() / "AppData/Local/JARVIS"
            if (
                not args.stop_file.resolve().is_relative_to(allowed.resolve())
                or args.stop_file.exists()
            ):
                raise ValueError("Stop signal must be a new file under local AppData JARVIS")
        asyncio.run(serve(args.host, args.port, args.backend_port, args.stop_file))


if __name__ == "__main__":
    main()
