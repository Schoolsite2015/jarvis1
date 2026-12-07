"""Authentication, session token management, host/origin allowlists, and rate limiting."""

import hmac
import os
import re
import secrets
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, cast

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from backend.core.config import get_settings
from backend.core.logging import get_logger

logger = get_logger("security.auth")

KNOWN_WEAK_OR_DEFAULT_TOKENS = {
    "local-dev-session-token",
    "local-dev-session-token-change-in-production",
    "change-me",
    "default",
    "password",
    "secret",
    "admin",
    "12345678901234567890123456789012",
}

# Strict production allowlists: only loopback IP and localhost
PROD_HOST_ALLOWLIST_PATTERN = re.compile(r"^(127\.0\.0\.1|localhost)(:\d+)?$", re.IGNORECASE)
PROD_ORIGIN_ALLOWLIST_PATTERN = re.compile(
    r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", re.IGNORECASE
)

# Test-mode allowlists: explicitly enabled via JARVIS_TEST_MODE="1"
TEST_HOST_ALLOWLIST_PATTERN = re.compile(
    r"^(127\.0\.0\.1|localhost|testserver|test)(:\d+)?$", re.IGNORECASE
)
TEST_ORIGIN_ALLOWLIST_PATTERN = re.compile(
    r"^https?://(127\.0\.0\.1|localhost|testserver|test)(:\d+)?$", re.IGNORECASE
)


def is_test_mode() -> bool:
    """Return True only if JARVIS_TEST_MODE is '1' within a verified pytest session.

    Refuses execution if JARVIS_TEST_MODE=1 is set outside pytest.
    """
    if os.environ.get("JARVIS_TEST_MODE") == "1":
        in_pytest = "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ
        if not in_pytest:
            raise RuntimeError(
                "Security refusal: JARVIS_TEST_MODE=1 is strictly prohibited outside pytest execution."
            )
        return True
    return False


def get_host_allowlist_pattern() -> re.Pattern[str]:
    """Return strict production or fixture-only test host allowlist."""
    return TEST_HOST_ALLOWLIST_PATTERN if is_test_mode() else PROD_HOST_ALLOWLIST_PATTERN


def get_origin_allowlist_pattern() -> re.Pattern[str]:
    """Return strict production or fixture-only test origin allowlist."""
    return TEST_ORIGIN_ALLOWLIST_PATTERN if is_test_mode() else PROD_ORIGIN_ALLOWLIST_PATTERN


# Backward compatibility aliases
HOST_ALLOWLIST_PATTERN = PROD_HOST_ALLOWLIST_PATTERN
ORIGIN_ALLOWLIST_PATTERN = PROD_ORIGIN_ALLOWLIST_PATTERN

# Strict upload routes permitted to receive multipart/form-data
MULTIPART_ALLOWLIST_ROUTES = {
    "/voice/stt/transcribe",
}


def validate_token_strength(token: str) -> None:
    """Validate that the session token is at least 32 characters and not a known default."""
    if token and token.strip() in KNOWN_WEAK_OR_DEFAULT_TOKENS:
        raise ValueError(
            "Security refusal: Session token cannot be a known default or weak string."
        )
    if not token or len(token) < 32:
        raise ValueError(
            f"Security refusal: Session token must be at least 32 characters (got {len(token) if token else 0})."
        )


def set_user_only_file_permissions(file_path: Path) -> None:
    """Apply restrictive user-only ACL/permissions to the token file."""
    try:
        if sys.platform == "win32":
            username = os.environ.get("USERNAME")
            if username:
                cmd = ["icacls", str(file_path), "/inheritance:r", "/grant:r", f"{username}:F"]
                subprocess.run(cmd, capture_output=True, check=False)
        else:
            os.chmod(str(file_path), 0o600)
    except Exception as e:
        logger.warning("Could not set strict file permissions on %s: %s", file_path, e)


def get_default_secrets_path() -> Path:
    """Return standard location for session_token.txt without triggering settings load."""
    configured_dir = os.environ.get("JARVIS_SECRETS_DIR")
    if configured_dir:
        return Path(configured_dir) / "session_token.txt"
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "JARVIS" / "secrets" / "session_token.txt"
    return Path.home() / ".jarvis" / "secrets" / "session_token.txt"


def get_or_create_session_token(token_path: Path | None = None) -> str:
    """Load or generate a cryptographic 32-byte URL-safe session token stored outside repo."""
    path = token_path or get_default_secrets_path()

    # Check environment override first if provided
    env_token = os.environ.get("JARVIS_SESSION_TOKEN")
    if env_token:
        validate_token_strength(env_token)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(env_token, encoding="utf-8")
                set_user_only_file_permissions(path)
        except Exception:
            pass
        return env_token

    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        validate_token_strength(token)
        return token

    # Generate fresh token
    new_token = secrets.token_urlsafe(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_token, encoding="utf-8")
    set_user_only_file_permissions(path)
    logger.info("Generated new per-install session token at %s", path)
    return new_token


def rotate_session_token(token_path: Path | None = None) -> str:
    """Rotate session token: generate new 32-byte token and overwrite disk location."""
    path = token_path or get_default_secrets_path()
    new_token = secrets.token_urlsafe(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new_token, encoding="utf-8")
    set_user_only_file_permissions(path)
    try:
        settings = get_settings()
        settings.security.session_token = new_token
    except Exception:
        pass
    logger.info("Rotated session token at %s", path)
    return new_token


class FailedAuthRateLimiter:
    """In-memory rate limiter tracking failed authentication attempts per IP."""

    def __init__(self, max_attempts: int = 10, window_seconds: int = 60) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = defaultdict(list)

    def record_failure(self, ip: str) -> None:
        now = time.time()
        cutoff = now - self.window_seconds
        self._failures[ip] = [t for t in self._failures[ip] if t > cutoff]
        self._failures[ip].append(now)

    def is_rate_limited(self, ip: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds
        valid_attempts = [t for t in self._failures.get(ip, []) if t > cutoff]
        return len(valid_attempts) >= self.max_attempts


rate_limiter = FailedAuthRateLimiter()


def verify_session_token(provided_token: str | None, valid_token: str) -> bool:
    """Constant-time token comparison."""
    if not provided_token or not valid_token:
        return False
    return hmac.compare_digest(provided_token.strip(), valid_token.strip())


class AuthSecurityMiddleware(BaseHTTPMiddleware):
    """FastAPI/Starlette middleware enforcing host, origin, json content-type, and auth token."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        path = request.url.path

        # 1. Unauthenticated health probe allowlist and CORS preflight OPTIONS
        if path == "/health" or request.method == "OPTIONS":
            return cast(Response, await call_next(request))

        client_ip = request.client.host if request.client else "unknown"

        # 2. Host header allowlist (prevent DNS rebinding)
        host_pattern = get_host_allowlist_pattern()
        host_header = request.headers.get("host", "").split(",")[0].strip()
        if not host_header or not host_pattern.match(host_header):
            logger.warning(
                "Rejected request with invalid Host header: '%s' from %s", host_header, client_ip
            )
            return JSONResponse(
                status_code=400,
                content={"detail": f"Invalid or forbidden Host header: '{host_header}'."},
            )

        # 3. Origin header check (for state-changing and CORS requests)
        origin_pattern = get_origin_allowlist_pattern()
        origin_header = request.headers.get("origin")
        if origin_header and not origin_pattern.match(origin_header.strip()):
            logger.warning(
                "Rejected request with untrusted Origin: '%s' from %s", origin_header, client_ip
            )
            return JSONResponse(
                status_code=403,
                content={"detail": f"Forbidden Origin: '{origin_header}' is not allowlisted."},
            )

        # 4. Enforce Content-Type on POST/PUT/PATCH (reject text/plain, form posts, and unauthorized multipart)
        if request.method in ("POST", "PUT", "PATCH"):
            content_type = request.headers.get("content-type", "").lower()
            is_json = "application/json" in content_type
            is_multipart = "multipart/form-data" in content_type

            # Restrict multipart/form-data strictly to allowlisted upload routes
            if is_multipart and path not in MULTIPART_ALLOWLIST_ROUTES:
                logger.warning(
                    "Rejected multipart/form-data request on non-upload route: '%s' from %s",
                    path,
                    client_ip,
                )
                return JSONResponse(
                    status_code=415,
                    content={
                        "detail": f"Unsupported Media Type: 'multipart/form-data' is restricted to allowlisted upload endpoints. Route '{path}' requires 'application/json'."
                    },
                )

            if not (is_json or (is_multipart and path in MULTIPART_ALLOWLIST_ROUTES)):
                logger.warning(
                    "Rejected %s request with unsupported Content-Type: '%s' on %s",
                    request.method,
                    content_type,
                    path,
                )
                return JSONResponse(
                    status_code=415,
                    content={
                        "detail": f"Unsupported Media Type: '{content_type}'. Content-Type must be 'application/json'."
                    },
                )

        # 5. Authorization Bearer Token verification
        auth_header = request.headers.get("authorization", "")
        provided_token = None
        if auth_header.startswith("Bearer "):
            provided_token = auth_header[7:].strip()

        settings = get_settings()
        valid_token = settings.security.session_token

        # Device credentials have no authority outside these exact chat-only routes.
        device_routes = {("GET", "/companion/device/status"), ("POST", "/companion/device/chat")}
        device_routes.add(("POST", "/companion/device/control/poll"))
        device_routes.update({("GET", "/companion/device/receptionist"), ("POST", "/companion/device/receptionist/availability")})
        if (request.method, path) in device_routes or (request.method, path) == ("POST", "/companion/device/enroll"):
            from backend.companion import companion_service

            if path == "/companion/device/enroll":
                if provided_token and companion_service.check_code_attempt(provided_token):
                    return cast(Response, await call_next(request))
            elif provided_token:
                device = await companion_service.authenticate(provided_token)
                if device:
                    request.state.companion = device
                    return cast(Response, await call_next(request))
            # Do not fall through to desktop credentials on device-only endpoints.
            provided_token = None

        # Valid token requests proceed immediately: legitimate clients are NEVER rate-limited
        if verify_session_token(provided_token, valid_token):
            return cast(Response, await call_next(request))

        # Check rate limiter for failed unauthenticated/bad-token attempts
        if rate_limiter.is_rate_limited(client_ip):
            logger.warning("Auth rate limit exceeded for client %s on %s", client_ip, path)
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many failed authentication attempts. Please retry later."},
            )

        rate_limiter.record_failure(client_ip)
        logger.warning(
            "Unauthorized access attempt to %s from %s (method: %s)",
            path,
            client_ip,
            request.method,
        )
        return JSONResponse(
            status_code=401,
            content={"detail": "Unauthorized: Invalid or missing bearer session token."},
        )

        return cast(Response, await call_next(request))
