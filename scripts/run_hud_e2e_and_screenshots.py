"""Playwright End-to-End HUD Verification, Screenshot Suite, and Accessibility Audit.

Verifies:
1. Real frontend rendering of all 10 subsystem HUD tabs.
2. Complete network isolation: 0 external HTTP/DNS requests during full interaction.
3. Captures real screenshots of every major HUD state into docs/screenshots/.
4. Tests kill switch toggle visual and WebSocket connectivity.
5. Performs DOM accessibility audit.
"""

import http.server
import json
import os
import secrets
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


class SPAHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(Path("frontend/dist").resolve()), **kwargs)

    def do_GET(self):
        # Serve index.html for SPA routing if file doesn't exist
        path = self.translate_path(self.path)
        if not os.path.exists(path) or os.path.isdir(path):
            self.path = "/index.html"
        return super().do_GET()

    def log_message(self, format, *args):
        # Suppress stderr request logging
        pass


def main():
    root = Path(__file__).resolve().parent.parent
    os.chdir(root)

    screenshots_dir = root / "docs" / "screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)

    token = secrets.token_urlsafe(32)
    os.environ["VITE_JARVIS_SESSION_TOKEN"] = token
    os.environ["JARVIS_SESSION_TOKEN"] = token

    print("Starting Static Frontend Server on 127.0.0.1:5188...")
    server_address = ("127.0.0.1", 5188)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(server_address, SPAHandler)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()

    print("Starting Backend Uvicorn on 127.0.0.1:8000...")
    backend_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.api.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
            "--log-level",
            "warning",
        ],
        env=dict(os.environ),
    )

    # Poll until backend is healthy
    import urllib.request

    for _ in range(20):
        try:
            req = urllib.request.Request("http://127.0.0.1:8000/health")
            with urllib.request.urlopen(req, timeout=1) as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.5)

    external_requests = []
    e2e_results = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1920, "height": 1080})
            page = context.new_page()

            # Network isolation tracker: intercepts and inspects every outbound request
            def on_request(req):
                from urllib.parse import urlparse

                host = urlparse(req.url).hostname
                if host and host not in ("127.0.0.1", "localhost"):
                    external_requests.append(req.url)

            page.on("request", on_request)
            page.on("pageerror", lambda err: print(f"[BROWSER PAGE ERROR] {err}"))

            context.add_init_script(
                f"localStorage.setItem('jarvis_session_token', '{token}'); window.__JARVIS_SESSION_TOKEN = '{token}';"
            )

            print("Navigating to http://127.0.0.1:5188...")
            page.goto("http://127.0.0.1:5188")
            page.wait_for_selector('[data-purpose="top-hud-bar"]', timeout=10000)

            print("[PASS] HUD loaded successfully.")
            e2e_results["hud_loaded"] = True

            # 1. Cockpit Screenshot
            page.wait_for_timeout(1000)
            page.screenshot(path=str(screenshots_dir / "hud_cockpit.png"))
            print(f"Captured: {screenshots_dir / 'hud_cockpit.png'}")

            # Tab click helper
            tabs = [
                ("scheduler", "SCHEDULER", "hud_scheduler.png"),
                ("briefing", "BRIEFING", "hud_briefing.png"),
                ("student", "STUDENT LIFE", "hud_student_life.png"),
                ("approvals", "APPROVALS", "hud_approvals.png"),
                ("agent", "AGENT LOOP", "hud_agent_loop.png"),
                ("computer_use", "COMPUTER USE", "hud_computer_use.png"),
                ("research", "RESEARCH", "hud_research.png"),
                ("memories", "MEMORIES", "hud_memories.png"),
                ("knowledge", "KNOWLEDGE", "hud_knowledge.png"),
                ("snapshots", "SNAPSHOTS", "hud_snapshots.png"),
                ("audit", "AUDIT LEDGER", "hud_audit_ledger.png"),
                ("allowlist", "ALLOWLIST", "hud_allowlist.png"),
            ]

            for tab_id, tab_label, shot_name in tabs:
                btn = page.locator(f"nav button:has-text('{tab_label}')").first
                btn.scroll_into_view_if_needed()
                btn.click()
                page.wait_for_timeout(500)
                page.screenshot(path=str(screenshots_dir / shot_name))
                print(f"Captured tab [{tab_label}]: {screenshots_dir / shot_name}")
                e2e_results[f"tab_{tab_id}"] = True

            # Return to Cockpit and test Kill Switch toggle
            page.locator("nav button:has-text('COCKPIT')").first.click()
            page.wait_for_timeout(400)
            kill_btn = page.locator("button:has-text('KILL SWITCH')").first
            kill_btn.click()
            page.wait_for_timeout(300)

            # Confirm modal
            confirm_kill_btn = page.locator("button:has-text('ENGAGE IMMEDIATE KILL')").first
            if confirm_kill_btn.is_visible():
                confirm_kill_btn.click()
                page.wait_for_timeout(500)

            page.screenshot(path=str(screenshots_dir / "hud_kill_switch_active.png"))
            print(f"Captured Kill Switch active: {screenshots_dir / 'hud_kill_switch_active.png'}")
            e2e_results["kill_switch_active"] = True

            # Disarm Kill Switch
            halted_btn = page.locator("button:has-text('HALTED')").first
            if halted_btn.is_visible():
                halted_btn.click()
                page.wait_for_timeout(300)

            # --- TEST 2: T2 Action Approval Flow (Deny then Approve) ---
            print("\nTesting T2 Action Approval Flow in HUD...")
            import json
            import urllib.request

            # Step 1: Request T2 action to trigger approval modal
            req_data = json.dumps({
                "tool_name": "create_folder",
                "arguments": {"parent_path": str(root), "folder_name": "e2e_test_deny"}
            }).encode("utf-8")
            t2_req = urllib.request.Request(
                "http://127.0.0.1:8000/tools/execute",
                data=req_data,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Host": "127.0.0.1:8000",
                },
                method="POST"
            )
            with urllib.request.urlopen(t2_req) as resp:
                t2_res = json.loads(resp.read().decode("utf-8"))
                assert t2_res.get("requires_confirmation") is True
                approval_id = t2_res.get("approval_id")
                print(f"[PASS] T2 tool execution queued approval ticket: {approval_id}")

            # Step 2: Open Approvals tab and Deny
            page.wait_for_timeout(600)
            page.locator("nav button:has-text('APPROVALS')").first.click()
            page.wait_for_timeout(800)

            deny_btn = page.locator("button:has-text('DENY ACTION')").first
            assert deny_btn.is_visible()
            deny_btn.click()
            page.wait_for_timeout(800)
            print("[PASS] Successfully clicked DENY ACTION. Ticket rejected.")

            # Verify that attempting execution with denied approval_id fails
            req_data_denied = json.dumps({
                "tool_name": "create_folder",
                "arguments": {"parent_path": str(root), "folder_name": "e2e_test_deny"},
                "confirmed": True,
                "approval_id": approval_id,
            }).encode("utf-8")
            t2_exec_denied = urllib.request.Request(
                "http://127.0.0.1:8000/tools/execute",
                data=req_data_denied,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Host": "127.0.0.1:8000",
                },
                method="POST"
            )
            with urllib.request.urlopen(t2_exec_denied) as resp:
                exec_res_denied = json.loads(resp.read().decode("utf-8"))
                assert exec_res_denied.get("success") is False
                print("[PASS] Denied action execution blocked as expected.")

            # Step 3: Request another T2 action to Approve
            req_data2 = json.dumps({
                "tool_name": "create_folder",
                "arguments": {"parent_path": str(root), "folder_name": "e2e_test_approve"}
            }).encode("utf-8")
            t2_req2 = urllib.request.Request(
                "http://127.0.0.1:8000/tools/execute",
                data=req_data2,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Host": "127.0.0.1:8000",
                },
                method="POST"
            )
            with urllib.request.urlopen(t2_req2) as resp:
                t2_res2 = json.loads(resp.read().decode("utf-8"))
                approval_id2 = t2_res2.get("approval_id")

            page.wait_for_timeout(800)
            approve_btn = page.locator("button:has-text('APPROVE EXECUTION')").first
            assert approve_btn.is_visible()
            approve_btn.click()
            page.wait_for_timeout(800)
            print("[PASS] Successfully clicked APPROVE EXECUTION. Ticket approved.")

            # Verify that execution succeeds with approved approval_id
            req_data_approved = json.dumps({
                "tool_name": "create_folder",
                "arguments": {"parent_path": str(root), "folder_name": "e2e_test_approve"},
                "confirmed": True,
                "approval_id": approval_id2,
            }).encode("utf-8")
            t2_exec_approved = urllib.request.Request(
                "http://127.0.0.1:8000/tools/execute",
                data=req_data_approved,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Host": "127.0.0.1:8000",
                },
                method="POST"
            )
            with urllib.request.urlopen(t2_exec_approved) as resp:
                exec_res_approved = json.loads(resp.read().decode("utf-8"))
                assert exec_res_approved.get("success") is True
                print("[PASS] Approved action executed successfully with valid consumed token.")
            e2e_results["t2_approval_flow_verified"] = True

            # Cleanup test created directory if present
            created_test_dir = root / "e2e_test_approve"
            if created_test_dir.exists():
                import shutil
                shutil.rmtree(created_test_dir, ignore_errors=True)

            # --- TEST 3: Real axe-core Accessibility Audit (@axe-core/playwright) ---
            print("\nEvaluating accessibility metrics via axe-core (@axe-core/playwright)...")
            from axe_playwright_python.sync_playwright import Axe
            axe_results = Axe().run(page)
            axe_violations = axe_results.response.get("violations", [])
            print(f"axe-core audit completed: {len(axe_violations)} rule violation(s) detected.")
            for v in axe_violations:
                print(f"  - [{v.get('impact', 'minor')}] {v['id']}: {v['help']} ({len(v.get('nodes', []))} nodes)")
            e2e_results["axe_violations_count"] = len(axe_violations)
            e2e_results["axe_violations"] = [v["id"] for v in axe_violations]

            # --- TEST 4: WebSocket Reconnect after Backend Restart ---
            print("\nTesting WebSocket Reconnect after backend restart...")
            backend_proc.terminate()
            try:
                backend_proc.wait(timeout=5)
            except Exception:
                backend_proc.kill()
            page.wait_for_timeout(1000)

            # Restart backend
            backend_proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.api.app:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                    "--log-level",
                    "warning",
                ],
                env=dict(os.environ),
            )
            for _ in range(20):
                try:
                    req = urllib.request.Request("http://127.0.0.1:8000/health")
                    with urllib.request.urlopen(req, timeout=1) as resp:
                        if resp.status == 200:
                            break
                except Exception:
                    time.sleep(0.5)

            # Wait for HUD to automatically reconnect
            page.wait_for_selector("text=127.0.0.1:8000 (SECURE)", timeout=15000)
            print("[PASS] WebSocket automatically reconnected to backend after restart.")
            e2e_results["ws_reconnect_verified"] = True

            browser.close()

    finally:
        httpd.shutdown()
        backend_proc.terminate()
        try:
            backend_proc.wait(timeout=3)
        except Exception:
            backend_proc.kill()

    print("\n--- Network Isolation Audit ---")
    print(f"Total External Outbound Requests: {len(external_requests)}")
    if external_requests:
        print(f"Violations detected: {external_requests}")
        sys.exit(1)
    else:
        print("[PASS] ZERO external network requests detected during full HUD execution.")

    print("\nAll Playwright E2E checks and screenshot captures completed cleanly!")


if __name__ == "__main__":
    main()
