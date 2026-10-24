"""Reproduction script for Robotics Studio issues on the real user path.

Strict constraints:
- NO test flags
- NO port override
- NO bypass_csp
- NO test servers
- Connects directly to http://127.0.0.1:5173 and http://localhost:5173
- Records console errors & warnings, network requests, WebSocket frames, button handlers
- Saves screenshots of Three.js mode and Offscreen mode
- Never kills any process not started by this script.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = ROOT / "docs" / "evidence"
SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"

EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = EVIDENCE_DIR / "robotics-fix3-reproduce.txt"


def log(msg: str, f=None) -> None:
    print(msg)
    if f:
        f.write(msg + "\n")
        f.flush()


def run_reproduction_for_url(url: str, url_label: str, f) -> None:
    log("\n" + "=" * 80, f)
    log(f"REPRODUCING ON REAL USER PATH: {url}", f)
    log("=" * 80, f)

    console_messages: list[dict[str, str]] = []
    network_requests: list[dict[str, str]] = []
    ws_events: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # Real user context: NO bypass_csp, standard viewport
        context = browser.new_context(viewport={"width": 1366, "height": 768})
        page = context.new_page()

        page.on("console", lambda msg: console_messages.append({"type": msg.type, "text": msg.text, "location": str(msg.location)}))
        page.on("pageerror", lambda err: console_messages.append({"type": "PAGE_ERROR", "text": str(err), "location": ""}))

        def on_request(req):
            network_requests.append({
                "method": req.method,
                "url": req.url,
                "resource_type": req.resource_type,
            })

        def on_response(res):
            for r in network_requests:
                if r["url"] == res.url and "status" not in r:
                    r["status"] = str(res.status)
                    break

        page.on("request", on_request)
        page.on("response", on_response)

        def on_websocket(ws):
            ws_events.append(f"WebSocket opened: {ws.url}")
            ws.on("framesent", lambda payload: ws_events.append(f"WS SENT: {payload[:120]}..."))
            ws.on("framereceived", lambda payload: ws_events.append(f"WS RECV: {payload[:120]}..."))
            ws.on("close", lambda: ws_events.append("WebSocket closed"))
            ws.on("socketerror", lambda err: ws_events.append(f"WebSocket error: {err}"))

        page.on("websocket", on_websocket)

        log(f"\n1. Navigating to {url}...", f)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=15000)
        except Exception as e:
            log(f"Navigation error: {e}", f)
            browser.close()
            return

        # Wait 4 seconds for Three.js render and initial streaming
        time.sleep(4.0)

        # Capture Three.js screenshot
        three_shot = SCREENSHOTS_DIR / f"robotics-fix3-reproduce-{url_label}-three.png"
        page.screenshot(path=str(three_shot))
        log(f"Saved Three.js mode screenshot: {three_shot}", f)

        # Record DOM state
        pelvis_text = ""
        banner_text = ""
        try:
            pelvis_el = page.locator("text=PELVIS Z:")
            if pelvis_el.count() > 0:
                pelvis_text = pelvis_el.first.locator("..").inner_text()
            banner_el = page.locator("[data-testid='viewport-overlay-banner']")
            if banner_el.count() > 0:
                banner_text = banner_el.inner_text()
        except Exception as e:
            pelvis_text = f"Error querying: {e}"

        log(f"Pelvis DOM readout: '{pelvis_text}'", f)
        log(f"Banner DOM text: '{banner_text}'", f)

        # Switch to Offscreen Mode
        log("\n2. Switching to Offscreen Mode...", f)
        try:
            offscreen_btn = page.locator("button:has-text('OFFSCREEN (PNG)')").first
            if offscreen_btn.count() > 0:
                offscreen_btn.click()
                time.sleep(2.5)
                offscreen_shot = SCREENSHOTS_DIR / f"robotics-fix3-reproduce-{url_label}-offscreen.png"
                page.screenshot(path=str(offscreen_shot))
                log(f"Saved Offscreen mode screenshot: {offscreen_shot}", f)
            else:
                log("Could not find OFFSCREEN button in DOM", f)
        except Exception as e:
            log(f"Error switching to offscreen: {e}", f)

        # Switch back to Three.js mode to test buttons
        try:
            three_btn = page.locator("button:has-text('THREE.JS (3D)')").first
            if three_btn.count() > 0:
                three_btn.click()
                time.sleep(1.0)
        except Exception:
            pass

        # Test Button Clicks & Handlers
        log("\n3. Testing Button Clicks & Handlers...", f)
        buttons_to_test = [
            ("STEP (+10)", "button:has-text('STEP (+10)')"),
            ("PUSH (+0.5 m/s)", "button:has-text('PUSH (+0.5 m/s)')"),
            ("PAUSE", "button:has-text('PAUSE')"),
            ("RESET", "button:has-text('RESET')"),
        ]

        button_results = []
        for btn_name, btn_selector in buttons_to_test:
            btn_el = page.locator(btn_selector).first
            if btn_el.count() > 0:
                req_count_before = len(network_requests)
                btn_el.click()
                time.sleep(1.0)
                new_reqs = network_requests[req_count_before:]
                button_results.append({
                    "button": btn_name,
                    "clicked": True,
                    "new_requests": new_reqs,
                })
                log(f"Clicked '{btn_name}': triggered {len(new_reqs)} network request(s): {new_reqs}", f)
            else:
                button_results.append({"button": btn_name, "clicked": False, "error": "Not found"})
                log(f"Button '{btn_name}' not found in DOM", f)

        # Report All Console Messages (Errors & Warnings)
        log("\n4. Console Messages (All Types):", f)
        errors_warnings = [m for m in console_messages if m["type"] in ("error", "warning", "PAGE_ERROR")]
        log(f"Total console messages: {len(console_messages)} (Errors/Warnings: {len(errors_warnings)})", f)
        for idx, m in enumerate(errors_warnings):
            log(f"  [{m['type'].upper()}] {m['text']} (at {m['location']})", f)

        # Report Network Requests
        log("\n5. Network Requests:", f)
        log(f"Total network requests: {len(network_requests)}", f)
        for r in network_requests:
            log(f"  {r.get('method')} {r.get('url')} -> Status: {r.get('status', 'PENDING')}", f)

        # Report WebSocket Events
        log("\n6. WebSocket Events:", f)
        log(f"Total WS events: {len(ws_events)}", f)
        for w in ws_events:
            log(f"  {w}", f)

        browser.close()


def main():
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        log("================================================================================", f)
        log("          ROBOTICS STUDIO REAL USER PATH REPRODUCTION REPORT                   ", f)
        log("================================================================================", f)

        run_reproduction_for_url("http://127.0.0.1:5173/?view=robotics_studio", "127_0_0_1", f)
        run_reproduction_for_url("http://localhost:5173/?view=robotics_studio", "localhost", f)

    print(f"\nReproduction complete. Raw output saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
