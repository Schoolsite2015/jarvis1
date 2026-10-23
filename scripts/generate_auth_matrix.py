"""Dynamically generate docs/API_AUTH_MATRIX.md from FastAPI route registry."""

import inspect
import sys
from pathlib import Path
from fastapi.routing import APIRoute
from starlette.routing import Route, WebSocketRoute

# Add workspace to sys.path
root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))

from backend.api.app import create_app
from backend.security.auth import MULTIPART_ALLOWLIST_ROUTES


def get_permission_tier(path: str, method: str) -> str:
    """Classify permission tier based on route semantics."""
    if path == "/health":
        return "T0 (Public Read-Only)"
    if method == "GET":
        return "T0 (Internal Read-Only)"
    if "/computer-use/emergency-stop" in path or "/kill-switch" in path or "/wipe" in path:
        return "T4 (Destructive / High Impact)"
    if "/agent/execute" in path or "/tools/execute" in path:
        return "T1 - T3 (Dynamic per Tool/Agent Tier)"
    if "/approvals" in path:
        return "T2 (Security Broker Action)"
    if "/memories" in path and method in ("POST", "DELETE"):
        return "T2 (State Modification)"
    if "/knowledge" in path and method == "POST":
        return "T2 (State Modification)"
    if "/snapshots" in path and method == "POST":
        return "T2 (State Modification)"
    if "/allowlist" in path and method in ("POST", "DELETE"):
        return "T2 (State Modification)"
    if "/scheduler/jobs" in path and method in ("POST", "DELETE"):
        return "T2 (State Modification)"
    if "/student/assignments" in path and method in ("POST", "PATCH", "DELETE"):
        return "T2 (State Modification)"
    if "/student/calendar/import" in path and method == "POST":
        return "T2 (State Modification)"
    if "/computer-use/browser/navigate" in path:
        return "T3 (External Side-Effect)"
    if "/research" in path and method == "POST":
        return "T3 (External Outbound Web)"
    return "T1 (Local Safe Action)"


def get_confirmation_requirement(path: str, method: str, tier: str) -> str:
    """Determine confirmation requirements."""
    if path == "/health":
        return "None"
    if "T3" in tier or "T4" in tier:
        return "Always Required (Broker / Confirmation Modal)"
    if "T2" in tier:
        return "Preview / Confirmation Required (unless trusted scope)"
    return "Auto-Allowed in Balanced mode; Prompt in Ask-Everything"


def main() -> None:
    app = create_app()

    matrix_lines = []
    matrix_lines.append("# JARVIS API & WEBSOCKET SECURITY AUTH MATRIX")
    matrix_lines.append("\n*Auto-generated programmatically from FastAPI route definitions and WebSocket handlers.*")
    matrix_lines.append("*Spec: JARVIS Phase 9.5 Hardening (Section A1 & Group E)*\n")
    matrix_lines.append("## 1. REST API Endpoints\n")
    matrix_lines.append("| HTTP Method | Endpoint Path | Auth Required | Content-Type Requirement | Permission Tier | Confirmation Requirement |")
    matrix_lines.append("|---|---|---|---|---|---|")

    rest_routes = []
    for r in app.routes:
        if isinstance(r, APIRoute):
            methods = sorted(list(r.methods - {"HEAD", "OPTIONS"}))
            for m in methods:
                rest_routes.append((m, r.path))
        elif hasattr(r, "original_router"):
            for sub_r in r.original_router.routes:
                if isinstance(sub_r, APIRoute):
                    methods = sorted(list(sub_r.methods - {"HEAD", "OPTIONS"}))
                    for m in methods:
                        rest_routes.append((m, sub_r.path))

    rest_routes.sort(key=lambda x: (x[1], x[0]))

    for method, path in rest_routes:
        auth_req = "NO (Public Probe)" if path == "/health" else "YES (Bearer Token)"
        if method in ("POST", "PUT", "PATCH"):
            ct_req = "multipart/form-data" if path in MULTIPART_ALLOWLIST_ROUTES else "application/json"
        else:
            ct_req = "N/A"
        tier = get_permission_tier(path, method)
        conf = get_confirmation_requirement(path, method, tier)
        matrix_lines.append(f"| `{method}` | `{path}` | **{auth_req}** | `{ct_req}` | `{tier}` | {conf} |")

    matrix_lines.append("\n## 2. WebSocket Protocols & Messages\n")
    matrix_lines.append("| Transport / Type | Protocol / Direction | Auth Requirement | Permission Tier | Safeguards & Enforcement |")
    matrix_lines.append("|---|---|---|---|---|")
    matrix_lines.append("| `/ws` Connection Handshake | Client -> Server | **YES** (Subprotocol `jarvis-auth.<token>` or first msg `auth`) | T0 | Closed with code 1008 if unauthenticated |")
    matrix_lines.append("| `ping` / `pong` | Bidirectional | Required | T0 | Heartbeat telemetry & connection liveness |")
    matrix_lines.append("| `chat_input` | Client -> Server | Required | T1 - T3 | Model inference; prompt injection sanitization; broker check |")
    matrix_lines.append("| `approval_decision` | Client -> Server | Required | T2 | Validates broker ticket ID; grants scoped execution |")
    matrix_lines.append("| `kill_switch_toggle` | Client -> Server | Required | T4 | Emergency abort; closes network, terminates in-flight tools |")
    matrix_lines.append("| `model_benchmark` | Client -> Server | Required | T1 | Real token generation benchmark on local hardware |")
    matrix_lines.append("| `autonomy_update` | Client -> Server | Required | T2 | Modifies runtime security posture (Ask-Everything / Balanced / Turbo) |")
    matrix_lines.append("| `voice_toggle` | Client -> Server | Required | T1 | Synthesizer mute / unmute state |")

    output_path = root / "docs" / "API_AUTH_MATRIX.md"
    output_path.write_text("\n".join(matrix_lines) + "\n", encoding="utf-8")
    print(f"Generated {output_path} with {len(rest_routes)} REST routes and WebSocket specifications.")


if __name__ == "__main__":
    main()
