"""Tests for SSRF-hardened Web Fetcher."""

import ipaddress
import pytest

from backend.research.fetcher import (
    BLOCKED_NETWORKS,
    SSRFSecurityError,
    is_blocked_ip,
    validate_url,
    web_fetcher,
)


def test_private_and_reserved_ips_blocked():
    """All private, loopback, link-local, CGNAT, and broadcast IPs are blocked."""
    prohibited_ips = [
        "127.0.0.1",
        "127.0.0.2",
        "10.0.0.1",
        "10.254.254.254",
        "172.16.0.1",
        "172.31.255.255",
        "192.168.0.1",
        "192.168.1.254",
        "169.254.169.254",  # AWS/Cloud metadata
        "100.64.0.1",       # CGNAT
        "0.0.0.0",
        "::1",              # IPv6 loopback
        "fe80::1",          # IPv6 link-local
        "fc00::1",          # IPv6 unique local
    ]
    for ip in prohibited_ips:
        parsed = ipaddress.ip_address(ip)
        assert is_blocked_ip(parsed), f"IP {ip} should be blocked!"


def test_validate_url_rejections():
    """URLs with userinfo, forbidden ports, non-http schemes, or private IPs are rejected."""
    # Userinfo rejected
    with pytest.raises(SSRFSecurityError, match="credentials are forbidden"):
        validate_url("http://admin:secret@example.com")

    # Non-http/https schemes rejected
    with pytest.raises(SSRFSecurityError, match="Invalid URL scheme"):
        validate_url("file:///etc/passwd")

    with pytest.raises(SSRFSecurityError, match="Invalid URL scheme"):
        validate_url("gopher://example.com")

    # Forbidden ports (only 80 and 443 permitted)
    with pytest.raises(SSRFSecurityError, match="Invalid port 8080"):
        validate_url("http://example.com:8080")

    with pytest.raises(SSRFSecurityError, match="Invalid port 22"):
        validate_url("http://example.com:22")

    # Localhost and direct private IPs rejected
    with pytest.raises(SSRFSecurityError, match="strictly blocked"):
        validate_url("http://localhost:80/secret")

    with pytest.raises(SSRFSecurityError, match="strictly blocked"):
        validate_url("http://127.0.0.1/admin")

    with pytest.raises(SSRFSecurityError, match="strictly blocked"):
        validate_url("http://192.168.1.1/setup")

    with pytest.raises(SSRFSecurityError, match="strictly blocked"):
        validate_url("http://169.254.169.254/latest/meta-data")


def test_valid_public_urls_accepted(monkeypatch):
    """Standard public domains on port 80/443 without userinfo are valid."""
    import socket

    def mock_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", mock_getaddrinfo)
    assert validate_url("https://www.python.org") == "https://www.python.org"
    assert validate_url("http://example.com/page") == "http://example.com/page"
    assert validate_url("https://en.wikipedia.org/wiki/Main_Page") == "https://en.wikipedia.org/wiki/Main_Page"


@pytest.mark.asyncio
async def test_fetch_ssrf_attempt_blocks_cleanly():
    """web_fetcher.fetch() raises SSRFSecurityError on malicious target."""
    with pytest.raises(SSRFSecurityError):
        await web_fetcher.fetch("http://127.0.0.1:8000/status")
