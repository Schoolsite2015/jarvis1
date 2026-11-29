"""Playwright UI screenshot & console-health capture tool for UI redesign gates.

Boots an isolated FastAPI backend (runtime data under %LOCALAPPDATA%/JARVIS/test-runs)
and serves the production Vite build (`frontend/dist`) via AssetServer with real auth.
Captures screenshots into `docs/ui-redesign/<output_subdir>/` across viewports and themes.
"""

from __future__ import annotations

import argparse
import asyncio
import functools
import json
import os
import re
import socket
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def capture(args: argparse.Namespace) -> int:
    runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / f"ui-capture-{uuid.uuid4().hex}"
    runtime.mkdir(parents=True)
    os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
    os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

    from backend.api.app import app
    from backend.core.config import get_settings
    from backend.desktop.runtime import AssetHandler, AssetServer

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    token = get_settings().security.session_token
    api = f"http://127.0.0.1:{port}"
    headers = {"Authorization": "Bearer " + token}

    out_dir = ROOT / "docs" / "ui-redesign" / args.subdir
    out_dir.mkdir(parents=True, exist_ok=True)

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False))
    serving = asyncio.create_task(server.serve())
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()

    console_errors: list[str] = []
    page_errors: list[str] = []

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            for _ in range(80):
                try:
                    if (await client.get(api + "/vault/status", headers=headers)).status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.15)
            else:
                raise RuntimeError("Owned backend unavailable")

            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)

                viewports: list[tuple[str, int, int, float]] = [
                    ("1280x720", 1280, 720, 1.0),
                    ("1920x1080", 1920, 1080, 1.0),
                ]
                if args.extra_sizes:
                    viewports.extend(
                        [
                            ("1333x700", 1333, 700, 1.0),
                            ("1440x900", 1440, 900, 1.0),
                            ("1280x720-dpr15", 1280, 720, 1.5),
                        ]
                    )

                themes = args.themes.split(",")
                nav_targets: list[tuple[str, str]] = [
                    ("home", r"^Home$"),
                    ("calls", r"^Call Center$"),
                    ("forms", r"^Form Filling$"),
                    ("tasks", r"^Tasks$"),
                    ("activity", r"^Activity$"),
                    ("memory", r"^Memory & Files$"),
                    ("research", r"^Research$"),
                    ("robotics", r"^Robotics$"),
                    ("settings", r"^Settings$"),
                ]

                for theme in themes:
                    for vp_name, w, h, dpr in viewports:
                        if theme != themes[0] and vp_name != "1280x720" and not args.all_theme_sizes:
                            continue
                        if vp_name != "1280x720" and args.primary_only_large:
                            targets = nav_targets
                        else:
                            targets = nav_targets

                        context = await browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=dpr)
                        await context.add_cookies(
                            [
                                {
                                    "name": "jarvis_ui",
                                    "value": assets.ui_capability,
                                    "url": f"http://127.0.0.1:{assets.server_port}",
                                    "httpOnly": True,
                                    "sameSite": "Strict",
                                }
                            ]
                        )
                        init_theme_js = (
                            f"localStorage.setItem('jarvis-theme', {json.dumps(theme)});"
                            if theme in {"night", "day"}
                            else ""
                        )
                        await context.add_init_script(
                            init_theme_js
                            + "window.pywebview={api:{get_bootstrap:async()=> ("
                            + json.dumps({"api_url": api, "session_token": token})
                            + ")}};"
                        )
                        page = await context.new_page()
                        page.on("pageerror", lambda err: page_errors.append(f"[{theme}/{vp_name}] {err}"))
                        page.on(
                            "console",
                            lambda msg: console_errors.append(f"[{theme}/{vp_name}] {msg.text}")
                            if msg.type == "error" and "WebGL" not in msg.text
                            else None,
                        )

                        await page.goto(f"http://127.0.0.1:{assets.server_port}/index.html?desktop=1")
                        try:
                            await page.get_by_text(re.compile(r"CORE CONNECTED|Connected", re.I)).first.wait_for(timeout=15_000)
                        except Exception:
                            pass
                        await asyncio.sleep(0.5)

                        for slug, pattern in targets:
                            btn = page.get_by_role("navigation", name="Primary Navigation").get_by_role("button", name=re.compile(pattern, re.I))
                            if await btn.count():
                                await btn.first.click()
                                await asyncio.sleep(0.35)
                            fname = f"{slug}-{theme}-{vp_name}.png" if len(themes) > 1 else f"{slug}-{vp_name}.png"
                            await page.screenshot(path=str(out_dir / fname), full_page=False)

                            if vp_name == "1280x720" and theme == themes[0] and args.subtabs:
                                sub_map: dict[str, list[tuple[str, str]]] = {
                                    "tasks": [("tasks-student", r"Student Life"), ("tasks-briefings", r"Briefings")],
                                    "activity": [("activity-audit", r"Audit Ledger"), ("activity-agent", r"Agent Loop")],
                                    "memory": [
                                        ("memory-vault", r"Private Vault"),
                                        ("memory-form-review", r"Form Review"),
                                        ("memory-memories", r"Memories"),
                                        ("memory-knowledge", r"Knowledge Base"),
                                        ("memory-snapshots", r"Snapshots"),
                                    ],
                                    "forms": [("forms-intake", r"Personal Vault Intake")],
                                    "research": [("research-monitors", r"Page Monitors")],
                                    "settings": [
                                        ("settings-appearance", r"^Appearance$"),
                                        ("settings-health", r"System Health"),
                                        ("settings-operator", r"Operator & Integrations"),
                                    ],
                                }
                                for sub_slug, sub_pat in sub_map.get(slug, []):
                                    sub_btn = page.get_by_role("main").locator("[role='tab'], button").filter(has_text=re.compile(sub_pat, re.I))
                                    if await sub_btn.count():
                                        await sub_btn.first.click()
                                        await asyncio.sleep(0.3)
                                        await page.screenshot(path=str(out_dir / f"{sub_slug}-{theme}-{vp_name}.png"))

                        await context.close()
                await browser.close()
    finally:
        server.should_exit = True
        await asyncio.wait_for(serving, timeout=15)
        assets.shutdown()

    report: dict[str, Any] = {
        "output_dir": str(out_dir),
        "console_errors": console_errors,
        "page_errors": page_errors,
        "screenshots": sorted(p.name for p in out_dir.glob("*.png")),
    }
    (out_dir / "capture-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Captured {len(report['screenshots'])} screenshots into {out_dir}")
    print(f"Console errors: {len(console_errors)}, Page errors: {len(page_errors)}")
    if page_errors:
        print("Page errors:", page_errors)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subdir", default="before", help="Subdirectory under docs/ui-redesign/")
    parser.add_argument("--themes", default="default", help="Comma-separated themes (e.g. night,day)")
    parser.add_argument("--extra-sizes", action="store_true", help="Also capture 1333x700, 1440x900, and DPR 1.5")
    parser.add_argument("--subtabs", action="store_true", help="Also capture secondary sub-tabs at 1280x720")
    parser.add_argument("--all-theme-sizes", action="store_true")
    parser.add_argument("--primary-only-large", action="store_true")
    args = parser.parse_args()
    return asyncio.run(capture(args))


if __name__ == "__main__":
    raise SystemExit(main())
