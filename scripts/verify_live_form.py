"""Authorized real Selenium website acceptance through the production private form HUD."""

import argparse
import asyncio
import functools
import json
import os
import re
import socket
import sqlite3
import sys
import threading
import uuid
import wave
from contextlib import closing
from pathlib import Path

import httpx
import uvicorn
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("live-form-acceptance-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402


async def main(command: str | None = None) -> None:
    from backend.api.app import app
    from backend.forms.live import live_forms
    from backend.vault.service import vault

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    token = get_settings().security.session_token
    api = f"http://127.0.0.1:{port}"
    headers = {"Authorization": "Bearer " + token}
    store = runtime / "secrets/private_vault/vault.db"
    sample = ("Text input: JARVIS Practice Applicant\n"
              "Textarea: Disposable form-filling acceptance test.\n"
              "Dropdown (select): Two\n"
              "Date picker: 10/29/2026\n")
    document = runtime / "jarvis-practice.txt"
    document.write_bytes(sample.encode())
    recording = runtime / "generated-form-command.wav"
    duration = 0.0
    if command == "voice":
        from backend.voice.stt import stt_engine
        from backend.voice.tts import WindowsSpeechTTS

        stt_engine.local_files_only = True
        await stt_engine.ensure_loaded()
        speech = await WindowsSpeechTTS().synthesize("Jarvis, open this website and fill my application form.")
        assert len(speech) > 44, "Real Windows speech fixture unavailable"
        recording.write_bytes(speech)
        with wave.open(str(recording)) as audio:
            duration = audio.getnframes() / audio.getframerate()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False))
    serving = asyncio.create_task(server.serve())
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()
    print("REAL authorized website: https://www.selenium.dev/selenium/web/web-form.html", flush=True)
    print("Owned runtime:", runtime, flush=True)
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            for _ in range(100):
                try:
                    if (await client.get(api + "/vault/status", headers=headers)).status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.2)
            else:
                raise AssertionError("Owned backend unavailable")
            assert (await client.post(api + "/vault/live/inspect", json={})).status_code == 401
            async with async_playwright() as playwright:
                audio_args = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--use-file-for-fake-audio-capture=" + str(recording)] if command == "voice" else []
                browser = await playwright.chromium.launch(headless=not bool(command), args=audio_args)
                context = await browser.new_context(viewport={"width": 1500, "height": 1100})
                if command == "voice":
                    await context.grant_permissions(["microphone"])
                await context.add_cookies([{"name": "jarvis_ui", "value": assets.ui_capability,
                    "url": f"http://127.0.0.1:{assets.server_port}", "httpOnly": True, "sameSite": "Strict"}])
                await context.add_init_script("window.pywebview={api:{get_bootstrap:async()=> (" + json.dumps({"api_url": api, "session_token": token}) + ")}};")
                page = await context.new_page()
                errors = []
                events = []
                def frame(payload):
                    if isinstance(payload, str):
                        try:
                            events.append(json.loads(payload))
                        except json.JSONDecodeError:
                            return
                page.on("websocket", lambda socket: socket.on("framereceived", frame))
                page.on("pageerror", lambda error: errors.append(str(error)))
                await page.goto(f"http://127.0.0.1:{assets.server_port}/index.html?desktop=1")
                await page.get_by_text("Core connected", exact=True).wait_for(timeout=30_000)

                async def pick_ui_select(label_name: str, option_text: str) -> None:
                    combo = page.get_by_role("combobox", name=label_name, exact=True)
                    await combo.click()
                    await page.get_by_role("option", name=option_text, exact=False).first.click()
                if command:
                    if command == "voice":
                        await page.get_by_role("button", name="Toggle Microphone", exact=True).click()
                        await page.get_by_role("button", name="Finish recording", exact=True).wait_for()
                        await asyncio.sleep(duration + 0.4)
                        await page.get_by_role("button", name="Finish recording", exact=True).click()
                    else:
                        await page.get_by_label("Message JARVIS or enter directive", exact=True).fill("JARVIS, open this website and fill my application form.")
                        await page.get_by_label("Message JARVIS or enter directive", exact=True).press("Enter")
                    await page.get_by_role("complementary", name="Application form task").wait_for(timeout=60_000)
                    if command == "voice":
                        recognized = [event for event in events if event.get("type") == "voice_transcript"]
                        assert recognized and "form" in recognized[-1]["transcript"].lower(), recognized
                        print("PASS real generated-speech input: normal HUD microphone control, MediaRecorder, authenticated voice message and actual local Whisper transcription; not a human microphone claim", flush=True)
                    assert any(event.get("type") == "tool_result" and event.get("result", {}).get("output", {}).get("state") == "awaiting_url" for event in events)
                    await page.get_by_label("Message JARVIS or enter directive", exact=True).fill("https://www.selenium.dev/selenium/web/web-form.html")
                    await page.get_by_label("Message JARVIS or enter directive", exact=True).press("Enter")
                    await page.get_by_role("button", name="Approve secure access", exact=True).click()
                    await page.get_by_role("dialog", name="Approve real form action").wait_for()
                    print("PASS normal command entry: real conversation command and URL follow-up opened one secure task beside chat; no technical menu navigation or direct executor invocation", flush=True)
                else:
                    await page.get_by_role("button", name="Form Filling", exact=True).click()
                    await page.get_by_role("button", name="Create vault · preview", exact=True).click()
                    await page.get_by_role("button", name="Approve this exact action", exact=True).click()
                    await expect(page.get_by_label("Real form URL", exact=True)).to_be_enabled()
                    await page.get_by_label("Real form URL", exact=True).fill("https://www.selenium.dev/selenium/web/web-form.html")
                    await page.get_by_role("button", name="Open real website", exact=True).click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                await expect(page.get_by_label("Value for Text input", exact=True)).to_be_visible(timeout=35_000)
                assert live_forms.job and live_forms.job["page"].url == "https://www.selenium.dev/selenium/web/web-form.html"
                real = live_forms.job["page"]
                assert not live_forms.headless
                assert await real.locator('[name="my-text"]').input_value() == ""
                await expect(page.get_by_label("Value for Password", exact=True)).to_have_count(0)
                print("PASS actual public website: visible Chromium navigated to Selenium over HTTPS; real DOM inspected; protected password excluded; no fixture HTML served", flush=True)
                await page.get_by_label("Provide form document", exact=True).set_input_files(str(document))
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                await page.get_by_label("Document source for Text input", exact=True).wait_for(timeout=25_000)
                for label in ("Text input", "Textarea", "Dropdown (select)", "Date picker"):
                    if not command:
                        await pick_ui_select("Document source for " + label, "jarvis-practice.txt")
                if command:
                    await expect(page.get_by_label("Value for Text input", exact=True)).to_have_value("JARVIS Practice Applicant")
                    await expect(page.get_by_role("combobox", name="Value for Dropdown (select)", exact=True)).to_contain_text("Two")
                    assert not any("JARVIS Practice Applicant" in json.dumps(event) for event in events), "Private extraction leaked to conversation transport"
                await page.get_by_label("Value for Default checkbox", exact=True).locator("xpath=ancestor::label[1]").click()
                await page.get_by_label("Value for Default radio", exact=True).locator("xpath=ancestor::label[1]").click()
                await pick_ui_select("Upload document for File input", "jarvis-practice.txt")
                print("PASS actual document intake: supplied approved sample encrypted in the existing vault, parsed locally, exact candidates selected for live fields; no missing facts invented", flush=True)
                async with page.expect_response(lambda response: response.request.method == "POST" and response.url == api + "/vault/live/prepare") as preparing:
                    await page.get_by_role("button", name="Fill actual website · approve exact data batch", exact=True).click()
                prepared = await preparing.value
                request = prepared.request
                auth = dict(headers, **{"X-Jarvis-Vault": request.headers["x-jarvis-vault"], "X-Jarvis-Vault-Client": request.headers["x-jarvis-vault-client"]})
                await page.get_by_role("dialog", name="Approve real form action").wait_for()
                assert await real.locator('[name="my-text"]').input_value() == ""
                async with page.expect_response(lambda response: response.request.method == "POST" and response.url == api + "/vault/live/execute" and "approval_id" in json.loads(response.request.post_data)) as executed:
                    await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                execution = await executed.value
                result = await execution.json()
                if result.get("status") != "filled_verify_application_state":
                    print("Owned disposable date-widget diagnostic:", await real.locator('[name="my-date"]').input_value(), flush=True)
                assert result["status"] == "filled_verify_application_state", result
                assert len(result["fields"]) == 7 and all(field["verified"] for field in result["fields"])
                assert await real.locator('[name="my-text"]').input_value() == "JARVIS Practice Applicant"
                assert await real.locator('[name="my-textarea"]').input_value() == "Disposable form-filling acceptance test."
                assert await real.locator('[name="my-select"]').input_value() == "2"
                assert await real.locator('[name="my-date"]').input_value() == "10/29/2026"
                assert await real.get_by_label("Default checkbox", exact=True).is_checked()
                assert await real.get_by_label("Default radio", exact=True).is_checked()
                assert await real.locator('[name="my-password"]').input_value() == ""
                selected = await real.locator('[name="my-file"]').evaluate("async e => ({name:e.files[0].name,text:await e.files[0].text()})")
                assert selected == {"name": "jarvis-practice.txt", "text": sample}
                assert real.url.endswith("/web-form.html")
                assert (await client.post(api + "/vault/live/execute", headers=auth, json=json.loads(execution.request.post_data))).status_code == 409
                await real.screenshot(path=str(runtime / "actual-selenium-form-filled.png"), full_page=True)
                if command:
                    await page.screenshot(path=str(runtime / "command-task-filled.png"), full_page=True)
                print("PASS actual form filling: seven real controls independently read back, including select/date/checkbox/radio and exact selected file bytes; password untouched; duplicate execution refused; stopped before submission", flush=True)
                # The user explicitly authorized Return to index and return, without submission.
                await pick_ui_select("Actual page action", "Return to index")
                await page.get_by_role("button", name="Fill and continue to selected page", exact=True).click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                for _ in range(100):
                    if real.url.endswith("/index.html"):
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Actual same-origin navigation not observed")
                await page.get_by_role("button", name="Return to previous page", exact=True).click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                for _ in range(100):
                    if real.url.endswith("/web-form.html"):
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Actual browser history return not observed")
                print("PASS actual navigation: authorized Return to index and browser-history return executed on the public site; no Submit activated", flush=True)
                with closing(sqlite3.connect(store)) as connection:
                    assert connection.execute("SELECT COUNT(*) FROM private_documents").fetchone()[0] == 1
                    assert connection.execute("SELECT COUNT(*) FROM private_form_operations").fetchone()[0] == 3
                assert b"JARVIS Practice Applicant" not in store.read_bytes()
                assert b"Disposable form-filling acceptance test." not in store.read_bytes()
                assert (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]
                await page.get_by_role("button", name="Close real browser", exact=True).click()
                await page.get_by_role("button", name="Lock and clear display", exact=True).click()
                for _ in range(50):
                    if not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]:
                        break
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Private display remained latched after confirmed closures")
                assert not errors, errors
                await browser.close()
                print("PASS private handling: encrypted document/action snapshots contain no sample plaintext, shield retained until real browser and HUD closed, all helpers cleaned up", flush=True)
                print("LIMIT: Selenium practice form has no required/invalid constraints or application wizard; validation recovery and true multi-step applications require separate acceptance. No actual application submitted.", flush=True)
    finally:
        if live_forms.job:
            await live_forms.close_job(live_forms.job)
        vault.revoke()
        server.should_exit = True
        await asyncio.wait_for(serving, timeout=15)
        assets.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--command", choices=["text", "voice"], help="Drive the normal conversation UI; voice uses explicitly generated speech through the ordinary HUD mic.")
    asyncio.run(main(parser.parse_args().command))
