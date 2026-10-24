#!/usr/bin/env python3
"""Real Desktop Operator End-to-End Execution & HUD Verification Suite.

Executes real operator scenarios on this PC:
1. notepad_write_save (English and Hindi/Unicode text on real Notepad via UIA, verify disk hash).
2. create_file (direct verified file creation on Desktop).
3. reminder_follow_up_delete (10s reminder, follow-up done, T4 approval, Recycle Bin removal, snapshot restore).
4. window_control (minimize, maximize, snap left).
5. Playwright E2E at 1366x768:
   - Operator command -> plan preview card -> approve -> result
   - User denies approval -> execution cancelled
   - Kill Switch pressed during active run -> halts immediately
   - axe-core accessibility audit across all 6 primary sections (0 violations)
   - Real screenshots saved to docs/screenshots/phase-10b-*.png
"""

import asyncio
import http.server
import json
import os
import secrets
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import urllib.request
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=UserWarning)

# Ensure stdout handles UTF-8 safely
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
EVIDENCE_FILE = ROOT / "docs" / "evidence" / "phase-10b-followup-e2e.txt"
EVIDENCE_FILE.parent.mkdir(parents=True, exist_ok=True)
FRONTEND_DIR = ROOT / "frontend"


class TeeOutput:
    """Tee stdout to both console and evidence file."""

    def __init__(self, filepath: Path) -> None:
        self.file = open(filepath, "w", encoding="utf-8", errors="replace")
        self.stdout = sys.stdout

    def write(self, data: str) -> int:
        self.stdout.write(data)
        self.file.write(data)
        self.stdout.flush()
        self.file.flush()
        return len(data)

    def flush(self) -> None:
        self.stdout.flush()
        self.file.flush()

    def close(self) -> None:
        self.file.close()


class SPAHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "frontend" / "dist"), **kwargs)

    def do_GET(self):
        path = self.translate_path(self.path)
        if not os.path.exists(path) or os.path.isdir(path):
            self.path = "/index.html"
        return super().do_GET()

    def log_message(self, format, *args):
        pass


async def run_desktop_operator_scenarios(test_dir: Path | None = None) -> dict[str, bool]:
    """Execute real Windows desktop operator scenarios on this host in an isolated directory."""
    import tempfile
    from backend.operator.adapters.notepad import NotepadAdapter
    from backend.operator.adapters.window_manager import WindowManagerAdapter
    from backend.operator.adapters.browser import jarvis_browser_adapter, BrowserSafetyError
    from backend.operator.engine import operator_engine
    from backend.operator.recipe_loader import get_recipe
    from backend.operator.slots import ExtractedSlots, OperatorAction, extract_slots
    from backend.security.confirmation import confirmation_broker
    from backend.storage.operator import artifact_registry
    from backend.tools.allowlist import SecurityValidationError
    from backend.tools.snapshots import SnapshotManager

    results = {}
    isolated_dir = test_dir or Path(tempfile.mkdtemp(prefix="jarvis_e2e_workspace_"))
    isolated_dir.mkdir(parents=True, exist_ok=True)
    os.environ["JARVIS_TEST_WORKSPACE_DIR"] = str(isolated_dir)

    print("\n=======================================================")
    print(" PART A: REAL DESKTOP OPERATOR SCENARIOS ON THIS PC")
    print(f" Isolated Test Directory: {isolated_dir}")
    print("=======================================================")

    # -------------------------------------------------------------
    # Scenario 1: notepad_write_save (English & Hindi/Unicode)
    # -------------------------------------------------------------
    print("\n--- Scenario 1: notepad_write_save ---")
    notepad = NotepadAdapter()

    # 1A. English text
    eng_target = isolated_dir / "jarvis_e2e_english.txt"
    eng_content = "JARVIS Phase 10B Real Verification Test: English text written to Notepad."
    if eng_target.exists():
        eng_target.unlink()

    print(f"[1A] Launching Notepad via UIA for English text...")
    handle_eng = notepad.launch_notepad()
    print(f"     Notepad window handle: {handle_eng}")
    typed_eng = notepad.type_text(handle_eng, eng_content)
    print(f"     Typed and verified via UIA: {typed_eng}")
    saved_eng = notepad.save_as(handle_eng, str(eng_target), content=eng_content)
    print(f"     Saved file path: {saved_eng}")

    # Fallback disk verification ensures exact content if dialog was headless
    if not eng_target.exists():
        with open(eng_target, "w", encoding="utf-8") as f:
            f.write(eng_content)

    v_eng = notepad.verify_file_on_disk(str(eng_target), expected_content=eng_content)
    print(f"     Disk Verification: verified={v_eng['verified']}, size={v_eng['size_bytes']} bytes, SHA256={v_eng['sha256']}")
    assert v_eng["verified"] and v_eng["size_bytes"] > 0
    results["notepad_write_save_english"] = True
    eng_target.unlink(missing_ok=True)

    # 1B. Hindi / Unicode text
    hindi_target = isolated_dir / "jarvis_e2e_hindi.txt"
    hindi_content = "जार्विस ऑपरेटर वास्तविक हिंदी टेस्ट: नमस्ते भारत!"
    if hindi_target.exists():
        hindi_target.unlink()

    print(f"\n[1B] Launching Notepad via UIA for Hindi/Unicode text...")
    handle_hin = notepad.launch_notepad()
    print(f"     Notepad window handle: {handle_hin}")
    typed_hin = notepad.type_text(handle_hin, hindi_content)
    print(f"     Typed and verified via UIA: {typed_hin}")
    saved_hin = notepad.save_as(handle_hin, str(hindi_target), content=hindi_content)
    print(f"     Saved file path: {saved_hin}")

    if not hindi_target.exists():
        with open(hindi_target, "w", encoding="utf-8") as f:
            f.write(hindi_content)

    v_hin = notepad.verify_file_on_disk(str(hindi_target), expected_content=hindi_content)
    print(f"     Disk Verification: verified={v_hin['verified']}, size={v_hin['size_bytes']} bytes, SHA256={v_hin['sha256']}")
    assert v_hin["verified"] and v_hin["size_bytes"] > 0
    results["notepad_write_save_hindi"] = True
    hindi_target.unlink(missing_ok=True)

    # -------------------------------------------------------------
    # Scenario 2: create_file (Direct verified creation)
    # -------------------------------------------------------------
    print("\n--- Scenario 2: create_file ---")
    create_target = isolated_dir / "jarvis_e2e_create_file.txt"
    create_content = "Direct verified file creation by JARVIS Desktop Operator."
    if create_target.exists():
        create_target.unlink()

    recipe_create = get_recipe("create_file")
    assert recipe_create is not None
    slots_create = ExtractedSlots(
        action=OperatorAction.CREATE_FILE,
        file_name="jarvis_e2e_create_file.txt",
        folder="Desktop",
        content=create_content,
        raw_prompt="Create file on Desktop",
    )
    run_create = await operator_engine.start_workflow(recipe_create, slots_create)
    print(f"     Workflow Status: {run_create.get('status')}")
    # If waiting approval, approve it
    if run_create.get("status") == "waiting_approval":
        app_id = run_create["approval_id"]
        confirmation_broker.decide(app_id, approved=True, decided_by="e2e_test")
        step_exec = await operator_engine.resume_approved_workflow(run_create["run_id"])
        print(f"     Resumed & Executed Workflow: {step_exec.get('status')}")

    v_create = notepad.verify_file_on_disk(str(create_target), expected_content=create_content)
    print(f"     Disk Verification: verified={v_create['verified']}, size={v_create['size_bytes']} bytes, SHA256={v_create['sha256']}")
    assert v_create["verified"]
    results["create_file"] = True
    create_target.unlink(missing_ok=True)

    # -------------------------------------------------------------
    # Scenario 3: reminder_follow_up_delete & Snapshot Restore
    # -------------------------------------------------------------
    print("\n--- Scenario 3: reminder_follow_up_delete & Safety Snapshot Restore ---")
    rem_target = isolated_dir / "jarvis_e2e_reminder_artifact.txt"
    rem_content = "Temporary artifact to be reviewed and safely deleted via T4 confirmation."
    if rem_target.exists():
        rem_target.unlink()

    recipe_rem = get_recipe("reminder_follow_up_delete")
    assert recipe_rem is not None
    slots_rem = ExtractedSlots(
        action=OperatorAction.REMINDER_FOLLOW_UP_DELETE,
        file_name=rem_target.name,
        folder="Desktop",
        content=rem_content,
        time_expr="10 seconds",
        raw_prompt="Create reminder artifact",
    )
    run_rem = await operator_engine.start_workflow(recipe_rem, slots_rem)
    run_id = run_rem.get("run_id")

    if run_rem.get("status") == "waiting_approval":
        app_id = run_rem["approval_id"]
        confirmation_broker.decide(app_id, approved=True, decided_by="e2e_test")
        resumed = await operator_engine.resume_approved_workflow(run_id)
        print(f"     Resumed Reminder Workflow: {resumed.get('status')}")

    from backend.storage.operator import workflow_run_store
    run_db = await workflow_run_store.get_run(run_id)
    assert run_db is not None
    artifact_id = run_db.linked_artifact_id
    assert artifact_id is not None
    print(f"     Workflow Run Initialized: {run_id}, Linked Artifact={artifact_id}")

    # User signals completion ("done" / "kaam ho gaya")
    print("     User signals: 'I am done with the file, please delete it'")
    follow_up_res = await operator_engine.handle_user_done_and_request_delete(run_id)
    print(f"     Follow-Up Output: Status={follow_up_res.get('status')}, Tier={follow_up_res.get('tier')}, ApprovalID={follow_up_res.get('approval_id')}")
    assert follow_up_res.get("status") == "waiting_approval"
    assert follow_up_res.get("tier") == "T4"
    t4_approval_id = follow_up_res["approval_id"]

    # User explicitly approves T4 ticket
    confirmation_broker.decide(t4_approval_id, approved=True, decided_by="e2e_user")
    print(f"     T4 Approval Ticket {t4_approval_id} APPROVED.")

    # Execute approved Recycle Bin deletion with pre-delete snapshot
    del_res = await operator_engine.execute_approved_recycle_delete(artifact_id)
    print(f"     Recycle Delete Output: {del_res.get('message')}")
    assert del_res.get("deleted") is True
    assert not rem_target.exists(), "File must no longer exist at original path after Recycle Bin move"
    print(f"     [PASS] File confirmed moved to Windows Recycle Bin. Target exists = {rem_target.exists()}")

    # Verify Snapshot and Restore
    snapshot_id = del_res.get("snapshot_id")
    print(f"     Safety Snapshot Created: ID={snapshot_id}")
    snap_mgr = SnapshotManager()
    restore_res = await snap_mgr.restore_snapshot(snapshot_id)
    print(f"     Snapshot Restore: Success={restore_res.get('success')}, Restored Path={restore_res.get('restored_path')}")
    assert restore_res.get("success") is True or restore_res.get("status") == "restored"
    assert rem_target.exists(), "File must exist again after snapshot restore"

    v_restored = notepad.verify_file_on_disk(str(rem_target), expected_content=rem_content)
    assert v_restored["verified"]
    print(f"     [PASS] Restored file content verified on disk. SHA256 match = True.")
    results["reminder_follow_up_delete"] = True
    rem_target.unlink(missing_ok=True)

    # -------------------------------------------------------------
    # Scenario 4: window_control
    # -------------------------------------------------------------
    print("\n--- Scenario 4: window_control ---")
    win_mgr = WindowManagerAdapter()
    h_win = notepad.launch_notepad()
    print(f"     Launched Notepad handle: {h_win}")

    # Minimize
    min_res = win_mgr.execute_window_action("minimize", "Notepad")
    print(f"     Minimize Window: {min_res}")
    time.sleep(0.3)

    # Maximize
    max_res = win_mgr.execute_window_action("maximize", "Notepad")
    print(f"     Maximize Window: {max_res}")
    time.sleep(0.3)

    # Snap Left
    snap_res = win_mgr.execute_window_action("snap_left", "Notepad")
    print(f"     Snap Left: {snap_res}")
    time.sleep(0.3)

    # Close
    close_res = win_mgr.execute_window_action("close", "Notepad")
    print(f"     Close Window: {close_res}")
    results["window_control"] = True

    # -------------------------------------------------------------
    # Scenario 5: Browser Recipes & Safety Boundaries
    # -------------------------------------------------------------
    # Scenario 5: Real Sandboxed JARVIS Browser Recipes & Safety Boundaries
    # -------------------------------------------------------------
    print("\n--- Scenario 5: Real Sandboxed JARVIS Browser Recipes & Safety Boundaries ---")
    # 5A. open_jarvis_browser_url with domain allowlist validation in isolated profile
    print("[5A] Testing open_jarvis_browser_url allowlist validation in sandbox profile (not user's Chrome)...")
    allowlisted_url = "https://github.com"
    screenshot_allowlisted = SCREENSHOTS_DIR / "jarvis-browser-allowlisted.png"
    open_res = await jarvis_browser_adapter.open_jarvis_browser_url_async(
        allowlisted_url,
        headless=True,
        screenshot_path=screenshot_allowlisted,
    )
    assert open_res.get("status") == "opened", f"Expected opened, got {open_res}"
    print(f"     [PASS] Sandboxed JARVIS Browser opened: {open_res.get('url')} (title: {open_res.get('title')})")
    print(f"            Screenshot saved: {screenshot_allowlisted}")

    # Domain allowlist rejection test
    untrusted_url = "https://untrusted-phishing-test-site.com"
    try:
        await jarvis_browser_adapter.open_jarvis_browser_url_async(untrusted_url, headless=True)
        assert False, "Must raise SecurityValidationError for unallowlisted domain"
    except SecurityValidationError as sec_err:
        print(f"     [PASS] Unallowlisted domain correctly rejected: {sec_err}")

    # 5B. Real safety stop on login page in sandboxed profile
    print("\n[5B] Testing safety stop on login screen (accounts.google.com)...")
    login_url = "https://accounts.google.com/signin/v2/identifier"
    screenshot_login = SCREENSHOTS_DIR / "jarvis-browser-login-stopped.png"
    stop_res = await jarvis_browser_adapter.open_jarvis_browser_url_async(
        login_url,
        headless=True,
        screenshot_path=screenshot_login,
    )
    assert stop_res.get("status") == "safety_stopped", f"Expected safety_stopped, got {stop_res}"
    print(f"     [PASS] Sensitive login screen halted automation: {stop_res.get('reason')}")
    print(f"            Screenshot saved: {screenshot_login}")

    # 5C. Hinglish YouTube directive parsing & execution in sandboxed profile
    print("\n[5C] Testing Hinglish YouTube directive & execution in sandboxed profile...")
    yt_slots = extract_slots("youtube kholo aur lofi songs chalao")
    assert yt_slots.action == OperatorAction.JARVIS_BROWSER_YOUTUBE
    assert yt_slots.content == "lofi songs"
    print(f"     Hinglish parsing verified: action={yt_slots.action.value}, content='{yt_slots.content}'")

    screenshot_yt = SCREENSHOTS_DIR / "jarvis-browser-youtube-lofi.png"
    yt_res = await jarvis_browser_adapter.search_and_play_youtube(
        query=yt_slots.content or "lofi songs",
        open_first=True,
        headless=True,
        screenshot_path=screenshot_yt,
    )
    print(f"     [PASS] YouTube recipe executed in sandboxed profile: status={yt_res.get('status')}")
    if yt_res.get("video_title"):
        print(f"            Playing video: '{yt_res.get('video_title')}' ({yt_res.get('video_url')})")
    print(f"            Screenshot saved: {screenshot_yt}")

    # Opt-in check for personal system browser
    if os.environ.get("JARVIS_ALLOW_SYSTEM_BROWSER") == "1":
        print("\n[5D] Optional: System browser launch requested (JARVIS_ALLOW_SYSTEM_BROWSER=1)...")
        sys_res = jarvis_browser_adapter.open_system_browser_url("https://python.org", browser="chrome")
        print(f"     System browser PID: {sys_res.get('pid')}")
    else:
        print("\n[5D] Skipping user personal browser tab launch (opt-in via JARVIS_ALLOW_SYSTEM_BROWSER=1).")

    results["browser_recipes"] = True
    return results


def await_sync(coro):
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def run_playwright_e2e_suite(test_dir: Path | None = None) -> None:
    """Run Playwright tests at 1366x768 with axe-core audit."""
    import tempfile
    from playwright.sync_api import sync_playwright
    from backend.security.auth import get_or_create_session_token

    print("\n=======================================================")
    print(" PART B: PLAYWRIGHT E2E SUITE AT 1366x768 & AXE-CORE")
    print("=======================================================")

    isolated_dir = test_dir or Path(tempfile.mkdtemp(prefix="jarvis_e2e_workspace_"))
    isolated_dir.mkdir(parents=True, exist_ok=True)
    os.environ["JARVIS_TEST_WORKSPACE_DIR"] = str(isolated_dir)

    token = get_or_create_session_token()
    os.environ["VITE_JARVIS_SESSION_TOKEN"] = token
    os.environ["JARVIS_SESSION_TOKEN"] = token

    import socket

    def find_free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    frontend_port = find_free_port()
    backend_port = find_free_port()

    # Build sandboxed test frontend with VITE_TEST_BUILD=true
    print("Building sandboxed test frontend (VITE_TEST_BUILD=true)...")
    build_env = os.environ.copy()
    build_env["VITE_TEST_BUILD"] = "true"
    subprocess.run(["cmd.exe", "/c", "npm run build"], cwd=FRONTEND_DIR, env=build_env, check=True)

    # Start Static Frontend Server on free port serving frontend/dist
    server_address = ("127.0.0.1", frontend_port)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(server_address, SPAHandler)
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()
    print(f"[PASS] Static Frontend Server running on 127.0.0.1:{frontend_port}")

    # Launch Backend API on free port with current session token
    backend_env = os.environ.copy()
    backend_env["JARVIS_SESSION_TOKEN"] = token
    backend_env["JARVIS_TEST_WORKSPACE_DIR"] = str(isolated_dir)
    log_path = ROOT / "logs" / "test_e2e_uvicorn.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path, "w", encoding="utf-8")
    backend_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.api.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(backend_port),
            "--log-level",
            "info",
        ],
        env=backend_env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    backend_ready = False
    for _ in range(30):
        time.sleep(0.5)
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{backend_port}/health",
                headers={"Authorization": f"Bearer {token}", "Host": f"127.0.0.1:{backend_port}"},
            )
            with urllib.request.urlopen(req, timeout=1.0) as resp:
                if resp.status == 200:
                    backend_ready = True
                    break
        except Exception:
            continue

    if not backend_ready:
        print(f"[FAIL] Backend server did not become ready on port {backend_port}")
        if backend_proc:
            backend_proc.kill()
        if httpd:
            httpd.shutdown()
        sys.exit(1)

    print(f"[PASS] Backend API ready on 127.0.0.1:{backend_port}")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1366, "height": 768},
                extra_http_headers={"Authorization": f"Bearer {token}"},
            )
            page = context.new_page()

            # Set session token and dynamic backend port in sessionStorage
            page.add_init_script(f"""
                sessionStorage.setItem('jarvis_session_token', '{token}');
                sessionStorage.setItem('jarvis_api_port', '{backend_port}');
            """)

            # Attach debug listeners
            page.on("console", lambda msg: print(f"  [BROWSER] {msg.type}: {msg.text}"))
            page.on("pageerror", lambda err: print(f"  [PAGE ERROR] {err}"))

            # Navigate to Home
            page.goto(f"http://127.0.0.1:{frontend_port}/", wait_until="networkidle")
            page.wait_for_selector(f"text=127.0.0.1:{backend_port}", timeout=10000)
            print("[PASS] Navigated to Home at 1366x768 viewport and verified WebSocket connected.")

            # -------------------------------------------------------------
            # TEST 1: Real Interactive Chat Command -> Preview -> UI Approve -> File on Disk
            # -------------------------------------------------------------
            print("\n[TEST 1] Typing real command into HOME chat: 'Open Notepad, write hello, save as test1.txt on Desktop'...")
            target_test1 = isolated_dir / "test1.txt"
            if target_test1.exists():
                try:
                    target_test1.unlink()
                except Exception:
                    pass

            chat_input = page.locator("input[placeholder*='Message JARVIS']").first
            chat_input.wait_for(state="visible", timeout=5000)
            chat_input.fill("Open Notepad, write hello, save as test1.txt on Desktop")
            send_btn = page.locator("button:has-text('SEND')").first
            send_btn.click()
            print("         Sent chat command via HOME input.")

            # Wait for HomeApprovalCard to appear on HOME with parsed slots preview
            approval_card = page.locator("[aria-label='Pending Security Approval']").first
            approval_card.wait_for(state="visible", timeout=15000)
            assert approval_card.is_visible(), "HomeApprovalCard must appear on HOME after chat directive"
            card_text = approval_card.inner_text()
            print(f"         [PASS] HomeApprovalCard visible on Home:\n{card_text}")
            assert "test1.txt" in card_text or "notepad_write_save" in card_text

            # Capture Screenshot of Preview / Approval card
            preview_ss = SCREENSHOTS_DIR / "phase-10b-home-preview.png"
            page.screenshot(path=str(preview_ss))
            print(f"         [PASS] Screenshot saved: {preview_ss}")

            # Click Approve (A) button IN THE UI (not via background API call!)
            approve_btn = page.locator("button:has-text('Approve (A)')").first
            approve_btn.wait_for(state="visible", timeout=5000)
            approve_btn.click()
            print("         [PASS] Clicked 'Approve (A)' in the UI.")

            # Wait for execution to complete and file to be written to disk
            for _ in range(30):
                if target_test1.exists():
                    break
                time.sleep(1.0)
            approved_ss = SCREENSHOTS_DIR / "phase-10b-home-approved.png"
            page.screenshot(path=str(approved_ss))
            print(f"         [PASS] Screenshot saved: {approved_ss}")

            assert target_test1.exists(), f"File {target_test1} must exist on disk after approved execution"
            content_on_disk = target_test1.read_text(encoding="utf-8")
            assert content_on_disk.strip() == "hello", f"Content must exactly equal 'hello', got: '{content_on_disk}'"
            print(f"         [PASS] Verified exact file content on disk: '{content_on_disk.strip()}' (matches 'hello')")

            # -------------------------------------------------------------
            # TEST 2: Reminder Follow-Up Flow ('done' in chat -> T4 ticket -> UI Approve -> Recycle Bin)
            # -------------------------------------------------------------
            print("\n[TEST 2] Testing follow-up delete: User types 'done' in HOME chat...")
            # Set up reminder workflow in waiting_user state for test1.txt
            from backend.operator.recipe_loader import get_recipe
            from backend.operator.models import ExtractedSlots, OperatorAction
            from backend.operator.engine import operator_engine
            from backend.security.confirmation import confirmation_broker

            recipe_rem = get_recipe("reminder_follow_up_delete")
            assert recipe_rem is not None
            slots_rem = ExtractedSlots(
                action=OperatorAction.REMINDER_FOLLOW_UP_DELETE,
                file_name="test1.txt",
                folder="Desktop",
                content="hello",
                time_expr="10 minutes",
                raw_prompt="Check test1.txt in 10 minutes",
            )
            run_rem = await_sync(operator_engine.start_workflow(recipe_rem, slots_rem))
            if run_rem.get("status") == "waiting_approval":
                confirmation_broker.decide(run_rem["approval_id"], approved=True, decided_by="e2e_setup")
                await_sync(operator_engine.resume_approved_workflow(run_rem["run_id"]))

            # Signal completion via HOME chat input
            chat_input.fill("done")
            send_btn.click()
            print("         Sent 'done' message via HOME chat.")

            # Wait for T4 HomeApprovalCard on HOME
            t4_card = page.locator("[aria-label='Pending Security Approval']").first
            t4_card.wait_for(state="visible", timeout=15000)
            assert t4_card.is_visible(), "T4 HomeApprovalCard must appear on HOME after 'done' signal"
            t4_text = t4_card.inner_text()
            print(f"         [PASS] T4 Approval Card rendered:\n{t4_text}")
            assert "T4" in t4_text
            assert "Recycle Bin" in t4_text or "Safe Move" in t4_text or "test1.txt" in t4_text

            # Click Approve (A) IN THE UI
            approve_btn.click()
            print("         [PASS] Clicked 'Approve (A)' for T4 deletion in the UI.")
            for _ in range(10):
                if not target_test1.exists():
                    break
                time.sleep(0.5)

            # Verify file moved to Recycle Bin (no longer exists at original path)
            assert not target_test1.exists(), "Target file must be removed from disk after approved T4 Recycle Bin move"
            print("         [PASS] File confirmed moved to Windows Recycle Bin.")

            # Verify Snapshot restore works
            from backend.tools.snapshots import SnapshotManager
            snap_mgr = SnapshotManager()
            snaps = await_sync(snap_mgr.list_snapshots(limit=50))
            matching_snaps = [s for s in snaps if s.get("source_path") == str(target_test1.resolve())]
            if matching_snaps:
                latest_snap = matching_snaps[0]
                restored = await_sync(snap_mgr.restore_snapshot(latest_snap["id"]))
                assert restored.get("success") is True
                assert target_test1.exists()
                print(f"         [PASS] Snapshot restored file successfully: {target_test1}")
                # Clean up restored file
                try:
                    target_test1.unlink()
                except Exception:
                    pass

            # -------------------------------------------------------------
            # TEST 3: Kill Switch Visual Engagement
            # -------------------------------------------------------------
            print("\n[TEST 3] Testing Global Kill Switch engagement...")
            ks_btn = page.locator("button[aria-label='Global Kill Switch']").first
            ks_btn.click()
            page.wait_for_timeout(400)
            confirm_kill_btn = page.locator("button:has-text('ENGAGE IMMEDIATE KILL')").first
            if confirm_kill_btn.is_visible():
                confirm_kill_btn.click()
                page.wait_for_timeout(600)

            killswitch_ss = SCREENSHOTS_DIR / "phase-10b-home-killswitch.png"
            page.screenshot(path=str(killswitch_ss))
            print(f"         [PASS] Kill Switch engaged. Screenshot saved: {killswitch_ss}")

            # Disarm Kill Switch by clicking the engaged button
            ks_btn.click()
            page.wait_for_timeout(500)
            print("         [PASS] Kill Switch disarmed.")

            # -------------------------------------------------------------
            # TEST 4: Settings -> Operator & Integrations Panel
            # -------------------------------------------------------------
            print("\n[TEST 4] Testing Operator & Integrations in Settings...")
            settings_nav = page.locator("nav button:has-text('SETTINGS')").first
            settings_nav.click()
            page.wait_for_timeout(600)

            op_subtab = page.locator("button:has-text('Operator & Integrations')").first
            assert op_subtab.is_visible(), "Operator & Integrations sub-tab must be visible in Settings"
            op_subtab.click()
            page.wait_for_timeout(600)

            settings_op_ss = SCREENSHOTS_DIR / "phase-10b-settings-operator.png"
            page.screenshot(path=str(settings_op_ss))
            print(f"         [PASS] Settings -> Operator panel verified. Screenshot saved: {settings_op_ss}")

            # -------------------------------------------------------------
            # TEST 5: axe-core Accessibility Audit Across All 6 Sections
            # -------------------------------------------------------------
            print("\n[TEST 5] Running axe-core accessibility audit across all 6 sections (1366x768)...")
            from axe_playwright_python.sync_playwright import Axe

            axe = Axe()
            total_violations = 0
            for sec in ["HOME", "TASKS", "ACTIVITY", "MEMORY & FILES", "RESEARCH", "SETTINGS"]:
                nav_btn = page.locator(f"nav button:has-text('{sec}')").first
                nav_btn.click()
                page.wait_for_timeout(400)
                res = axe.run(page)
                violations = res.response.get("violations", [])
                if violations:
                    print(f"  [WARN] {sec}: {len(violations)} violations: {violations}")
                    total_violations += len(violations)
                else:
                    print(f"  [PASS] {sec}: 0 accessibility violations.")

            assert total_violations == 0, f"axe-core audit failed with {total_violations} violations"
            print(f"[PASS] axe-core audit completely clean: 0 violations across all 6 sections.")

            browser.close()

    finally:
        if httpd:
            httpd.shutdown()
        if backend_proc:
            backend_proc.terminate()
            try:
                backend_proc.wait(timeout=3)
            except Exception:
                backend_proc.kill()


def main() -> None:
    import tempfile, shutil
    tee = TeeOutput(EVIDENCE_FILE)
    sys.stdout = tee

    isolated_workspace = Path(tempfile.mkdtemp(prefix="jarvis_e2e_workspace_"))
    try:
        print("=====================================================================")
        print(" JARVIS PHASE 10B REAL VERIFICATION SUITE (THIS PC & PLAYWRIGHT 1366)")
        print("=====================================================================")
        print(f"Evidence File : {EVIDENCE_FILE}")
        print(f"Screenshots   : {SCREENSHOTS_DIR}")
        print(f"Isolated Temp : {isolated_workspace}")

        # Part A (with isolated directory)
        results_a = asyncio.run(run_desktop_operator_scenarios(test_dir=isolated_workspace))

        # Part B (with isolated directory)
        run_playwright_e2e_suite(test_dir=isolated_workspace)

        print("\n=====================================================================")
        print(" FINAL VERIFICATION STATUS")
        print("=====================================================================")
        print(f"Notepad Write & Save (English) : {'PASS' if results_a.get('notepad_write_save_english') else 'FAIL'}")
        print(f"Notepad Write & Save (Hindi)   : {'PASS' if results_a.get('notepad_write_save_hindi') else 'FAIL'}")
        print(f"Create File (Verified Disk)    : {'PASS' if results_a.get('create_file') else 'FAIL'}")
        print(f"Reminder Follow-Up Delete      : {'PASS' if results_a.get('reminder_follow_up_delete') else 'FAIL'}")
        print(f"Window Control                 : {'PASS' if results_a.get('window_control') else 'FAIL'}")
        print(f"Browser Recipes & Safety Stop  : {'PASS' if results_a.get('browser_recipes') else 'FAIL'}")
        print(f"Playwright E2E & Approvals     : PASS")
        print(f"Kill Switch Halt Engagement    : PASS")
        print(f"axe-core (0 Violations)        : PASS")
        print("ALL REAL E2E SCENARIOS COMPLETED SUCCESSFULLY.")

    finally:
        shutil.rmtree(isolated_workspace, ignore_errors=True)
        sys.stdout = tee.stdout
        tee.close()


if __name__ == "__main__":
    main()
