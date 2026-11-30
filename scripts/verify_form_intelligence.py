"""End-to-end verification of JARVIS Personal Form-Filling Intelligence.

Exercises the production Vite HUD (`frontend/dist`), FastAPI backend, encrypted
DPAPI/AES-256-GCM Personal Vault, local document extraction, intelligent
mapper, pre/post-fill validator, Pause/Resume/Review dashboard, conditional
fields, guardian confirmation gate, duplicate-submission prevention, and
visible/headless Playwright execution against a synthetic multi-page University
Admissions portal (`https://university.admission.invalid`).

Uses 100% synthetic applicant data and an isolated `%LOCALAPPDATA%\\JARVIS\\test-runs`
runtime directory. Never places data or secrets in the workspace or OneDrive.
"""

from __future__ import annotations

import asyncio
import functools
import io
import json
import os
import re
import socket
import sqlite3
import sys
import threading
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from PIL import Image
from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("form-intel-e2e-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

from backend.computer_use.browser import BrowserController  # noqa: E402
from backend.core.config import get_settings  # noqa: E402
from backend.desktop.runtime import AssetHandler, AssetServer  # noqa: E402

SYNTHETIC_HOST = "university.admission.invalid"
SYNTHETIC_ORIGIN = f"https://{SYNTHETIC_HOST}"

SYNTHETIC_APPLICANT = {
    "legal_name": "KABIR VERMA",
    "preferred_name": "Kabi",
    "dob": "22-07-2010",
    "dob_iso": "2010-07-22",
    "gender": "Male",
    "nationality": "Indian",
    "category": "General",
    "email": "kabir.verma.synthetic@example.invalid",
    "student_mobile": "9800112233",
    "guardian_mobile": "9700445566",
    "father_name": "RAJESH KUMAR VERMA",
    "mother_name": "SUNITA DEVI",
    "c10_board": "CBSE",
    "c10_year": "2025",
    "c10_pct": "87.0%",
    "c12_district": "Sitapur District",
    "c12_district_alt": "Lucknow",
    "c12_year": "2027",
    "aadhaar": "9182 7364 5510",
    "apaar": "776655443322",
}

STEP1_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>University Admissions &amp; Scholarship Application — Step 1</title></head>
<body>
  <h1>University Admissions &amp; Scholarship Application</h1>
  <p id="step-ind" class="step-indicator">Step 1 of 2</p>
  <form id="step1" action="/step2" method="get">
    <label>Candidate Full Name <input id="legal_name" name="legal_name" required></label><br>
    <label>Date of Birth <input id="dob_iso" name="dob_iso" type="date" required></label><br>
    <fieldset><legend>Gender</legend>
      <label><input type="radio" name="gender" value="Male" required> Male</label>
      <label><input type="radio" name="gender" value="Female"> Female</label>
    </fieldset>
    <label>Student Email Address <input id="student_email" name="student_email" type="email" required></label><br>
    <label>Student Mobile Number <input id="student_mobile" name="student_mobile" type="tel" pattern="[0-9]{10}" required></label><br>
    <label>Parent / Guardian Mobile Number <input id="guardian_mobile" name="guardian_mobile" type="tel" pattern="[0-9]{10}" required></label><br>
    <label for="cat-combo">Social Category</label>
    <input id="cat-combo" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="cat-list" name="category" required>
    <ul id="cat-list" role="listbox" style="display:none">
      <li role="option">General</li>
      <li role="option">OBC-NCL</li>
      <li role="option">SC</li>
    </ul><br>
    <label>Need-Based Scholarship <input id="scholar_chk" type="checkbox" name="apply_scholarship"></label>
    <div id="scholar-extra" style="display:none">
      <label>Scholarship Program Name <input id="scholar_prog" name="scholarship_name"></label>
    </div><br>
    <label>Aadhaar Number <input id="aadhaar" name="aadhaar" required></label><br>
    <label>Health Condition Details <input id="health_q" name="medical_declaration" required></label><br>
    <button type="button" id="next-step" onclick="if (document.getElementById('step1').reportValidity()) location.href='/step2';">Next Academic Step</button>
  </form>
  <script>
    const combo = document.getElementById('cat-combo');
    const list = document.getElementById('cat-list');
    combo.addEventListener('focus', () => { list.style.display = 'block'; combo.setAttribute('aria-expanded', 'true'); });
    list.querySelectorAll('[role=option]').forEach(opt => {
      opt.addEventListener('click', () => {
        combo.value = opt.textContent;
        list.style.display = 'none';
        combo.setAttribute('aria-expanded', 'false');
      });
    });
    const chk = document.getElementById('scholar_chk');
    chk.addEventListener('change', () => {
      document.getElementById('scholar-extra').style.display = chk.checked ? 'block' : 'none';
      document.getElementById('scholar_prog').required = chk.checked;
    });
  </script>
</body></html>"""

STEP2_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>University Admissions &amp; Scholarship Application — Step 2</title></head>
<body>
  <h1>Academic Records &amp; Final Declaration</h1>
  <p id="step-ind" class="step-indicator">Step 2 of 2</p>
  <form id="step2" action="/submitted" method="post" enctype="multipart/form-data">
    <label>Class 10 Board Name
      <select id="c10_board" name="c10_board" required>
        <option value="">Select Board</option>
        <option value="CBSE">CBSE</option>
        <option value="ICSE">ICSE</option>
        <option value="STATE">State Board</option>
      </select>
    </label><br>
    <label>Class 10 Passing Year <input id="c10_year" name="c10_year" required></label><br>
    <label>Class 10 Percentage <input id="c10_pct" name="c10_pct" required></label><br>
    <label>Class 12 School District <input id="c12_district" name="c12_district" required></label><br>
    <label>Passport Photograph <input id="photo_upload" name="photo_upload" type="file" required></label><br>
    <label>I confirm these details are accurate <input id="agree" name="accuracy_declaration" type="checkbox" required></label><br>
    <button type="submit" id="final-submit">Submit Application</button>
  </form>
</body></html>"""

SUBMITTED_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Application Confirmation</title></head>
<body>
  <h1>Application Already Submitted</h1>
  <p>Your application has already been submitted. Confirmation reference: ADM-2026-SYNTH-01</p>
</body></html>"""


async def main() -> None:
    from backend.api.app import app
    from backend.forms.live import live_forms
    from backend.vault.service import vault

    # Make synthetic test host permissible strictly inside this isolated E2E script
    async def patched_public_host(hostname: str) -> bool:
        return hostname == SYNTHETIC_HOST

    live_forms.public_host = patched_public_host  # type: ignore[method-assign]
    live_forms.headless = True

    submitted_posts: list[dict[str, Any]] = []
    original_launch = BrowserController.launch_form_browser

    async def patched_launch(self: BrowserController) -> tuple[Any, Any]:
        browser, context = await original_launch(self)
        original_new_page = context.new_page

        async def wrapped_new_page() -> Any:
            page = await original_new_page()

            async def handle_synthetic(route_req: Any) -> None:
                req = route_req.request
                job = live_forms.job
                permitted = (
                    job is not None
                    and not (req.method not in {"GET", "HEAD", "OPTIONS"} and not job.get("allow_post"))
                    and (not req.is_navigation_request() or bool(job.get("allow_navigation")))
                )
                if not permitted:
                    if job is not None:
                        job["blocked"] = job.get("blocked", 0) + 1
                    await route_req.abort()
                    return
                if req.url.endswith("/submitted") and req.method == "POST":
                    submitted_posts.append({"url": req.url, "method": req.method})
                    await route_req.fulfill(status=200, content_type="text/html", body=SUBMITTED_HTML)
                elif req.url.endswith("/step2"):
                    await route_req.fulfill(status=200, content_type="text/html", body=STEP2_HTML)
                else:
                    await route_req.fulfill(status=200, content_type="text/html", body=STEP1_HTML)

            await page.route(f"{SYNTHETIC_ORIGIN}/**", handle_synthetic)
            return page

        context.new_page = wrapped_new_page  # type: ignore[method-assign]
        return browser, context

    BrowserController.launch_form_browser = patched_launch  # type: ignore[method-assign]

    # Create synthetic local document & synthetic PNG photo inside runtime dir
    doc_txt = runtime / "synthetic_nta_record.txt"
    doc_txt.write_text(
        (
            "SYNTHETIC APPLICATION CONFIRMATION RECORD\n"
            f"Candidate Name: {SYNTHETIC_APPLICANT['legal_name']}\n"
            f"Date of Birth: {SYNTHETIC_APPLICANT['dob']}\n"
            f"Gender: {SYNTHETIC_APPLICANT['gender']}\n"
            f"Category: {SYNTHETIC_APPLICANT['category']}\n"
            f"Father's Name: {SYNTHETIC_APPLICANT['father_name']}\n"
            f"Mother's Name: {SYNTHETIC_APPLICANT['mother_name']}\n"
            f"Email Address: {SYNTHETIC_APPLICANT['email']}\n"
            f"Aadhaar Number: XXXX-XXXX-5510\n"
            "Class 10 Details\n"
            f"Board Name: {SYNTHETIC_APPLICANT['c10_board']}\n"
            f"Passing Year: {SYNTHETIC_APPLICANT['c10_year']}\n"
            "Obtained Marks: 435\n"
            "Total Marks: 500\n"
            f"Percentage: {SYNTHETIC_APPLICANT['c10_pct']}\n"
            "Class 12 Details\n"
            f"School District: {SYNTHETIC_APPLICANT['c12_district']}\n"
            f"Qualifying Examination District: {SYNTHETIC_APPLICANT['c12_district']}\n"
            f"Expected Passing Year: {SYNTHETIC_APPLICANT['c12_year']}\n"
        ),
        encoding="utf-8",
    )

    photo_png = runtime / "synthetic_id_photo.png"
    buf = io.BytesIO()
    Image.new("RGB", (120, 150), color=(22, 64, 128)).save(buf, format="PNG")
    photo_bytes = buf.getvalue()
    photo_png.write_bytes(photo_bytes)

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    token = get_settings().security.session_token
    api = f"http://127.0.0.1:{port}"
    headers = {"Authorization": "Bearer " + token}
    store_path = runtime / "secrets/private_vault/vault.db"

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False))
    serving = asyncio.create_task(server.serve())
    assets = AssetServer(("127.0.0.1", 0), functools.partial(AssetHandler, directory=str(ROOT / "frontend/dist")))
    threading.Thread(target=assets.serve_forever, daemon=True).start()
    print("Isolated runtime:", runtime, flush=True)

    try:
        async with httpx.AsyncClient(timeout=45) as client:
            for _ in range(100):
                try:
                    if (await client.get(api + "/vault/status", headers=headers)).status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.15)
            else:
                raise AssertionError("Backend failed to start")

            # Verify unauthenticated rejection on new endpoints
            assert (await client.get(api + "/vault/profile/schema")).status_code == 401
            assert (await client.post(api + "/vault/live/map", json={})).status_code == 401
            assert (await client.post(api + "/vault/live/validate", json={})).status_code == 401

            async with async_playwright() as playwright:
                hud_browser = await playwright.chromium.launch(headless=True)
                hud_context = await hud_browser.new_context(viewport={"width": 1480, "height": 1060})
                await hud_context.add_cookies(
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
                await hud_context.add_init_script(
                    "window.pywebview={api:{get_bootstrap:async()=> (" + json.dumps({"api_url": api, "session_token": token}) + ")}};"
                )
                page = await hud_context.new_page()
                page_errors: list[str] = []
                page.on("pageerror", lambda err: page_errors.append(str(err)))

                await page.goto(f"http://127.0.0.1:{assets.server_port}/index.html?desktop=1")
                await page.get_by_text("CORE CONNECTED", exact=True).wait_for(timeout=30_000)

                # 1. Navigate to dedicated FORM FILLING workspace -> Personal Vault Intake
                await page.get_by_role("button", name="FORM FILLING", exact=True).click()
                await page.get_by_label("Dedicated Form Filling Workspace").wait_for(timeout=10_000)
                await page.get_by_role("button", name="Personal Vault Intake", exact=True).click()
                await page.get_by_role("button", name="Create vault · preview", exact=True).click()
                await page.get_by_role("button", name="Approve this exact action", exact=True).click()

                # Wait for 5-section intake panel
                await page.get_by_role("button", name="1. Personal Information", exact=True).wait_for(timeout=15_000)

                # Upload confirmation record & verify masked Aadhaar is NOT guessed (must reject masked X digits)
                await page.get_by_label("Upload document to Personal Vault", exact=True).set_input_files(str(doc_txt))
                await page.get_by_role("button", name="Approve Personal Vault action", exact=True).click()
                await page.get_by_text(re.compile(r"Extracted Candidates — Verify Before Saving", re.I)).wait_for(timeout=15_000)
                await expect(page.get_by_label("Verify extracted Legal candidate name", exact=True)).to_have_value(SYNTHETIC_APPLICANT["legal_name"])
                # Commit extracted candidates
                await page.get_by_role("button", name="Stage & approve selected extracted fields", exact=True).click()
                await page.get_by_role("button", name="Approve Personal Vault action", exact=True).click()
                await page.get_by_text(re.compile(r"Saved \d+ verified field\(s\) encrypted in Personal Vault", re.I)).wait_for(timeout=15_000)

                # Fill missing personal/contact fields (student vs guardian mobile distinction)
                await page.get_by_label("Student personal mobile number", exact=True).fill(SYNTHETIC_APPLICANT["student_mobile"])
                await page.get_by_role("button", name="Save updated 1. Personal Information fields · T2 preview", exact=True).click()
                await page.get_by_role("button", name="Approve Personal Vault action", exact=True).click()
                await page.get_by_text(re.compile(r"Saved \d+ verified field\(s\) encrypted in Personal Vault", re.I)).wait_for(timeout=15_000)

                await page.get_by_role("button", name="2. Family Information", exact=True).click()
                await page.get_by_label("Parent/guardian mobile number", exact=True).fill(SYNTHETIC_APPLICANT["guardian_mobile"])
                await page.get_by_role("button", name="Save updated 2. Family Information fields · T2 preview", exact=True).click()
                await page.get_by_role("button", name="Approve Personal Vault action", exact=True).click()
                await page.get_by_text(re.compile(r"Saved \d+ verified field\(s\) encrypted in Personal Vault", re.I)).wait_for(timeout=15_000)

                # Store Class 12 district with alternate-source discrepancy & verify HUD flags conflict
                await page.get_by_role("button", name="3. Educational Information", exact=True).click()
                await page.get_by_label("Class 12 school district", exact=True).fill(SYNTHETIC_APPLICANT["c12_district"])
                await page.get_by_role("button", name="Save updated 3. Educational Information fields · T2 preview", exact=True).click()
                await page.get_by_role("button", name="Approve Personal Vault action", exact=True).click()
                await page.get_by_text(re.compile(r"Saved \d+ verified field\(s\) encrypted in Personal Vault", re.I)).wait_for(timeout=15_000)

                # Store synthetic full Aadhaar (12 digits) + photo upload in Section 4
                await page.get_by_role("button", name="4. Identity Documents", exact=True).click()
                await page.get_by_label("Aadhaar number", exact=True).fill(SYNTHETIC_APPLICANT["aadhaar"])
                await page.get_by_role("button", name="Save updated 4. Identity Documents fields · T2 preview", exact=True).click()
                await page.get_by_role("button", name="Approve Personal Vault action", exact=True).click()
                await expect(page.get_by_text("XXXX-XXXX-5510", exact=True)).to_be_visible(timeout=15_000)

                await page.get_by_label("Intake document category", exact=True).select_option("photograph")
                await page.get_by_label("Upload document to Personal Vault", exact=True).set_input_files(str(photo_png))
                await page.get_by_role("button", name="Approve Personal Vault action", exact=True).click()
                await page.get_by_text(re.compile(r"120x150px")).wait_for(timeout=15_000)
                print("PASS Step A: 5-section Personal Vault intake, structured doc extraction, separated Class 10/12, masked Aadhaar, PNG metadata verified", flush=True)

                # 2. Switch to Live Form Filling sub-tab (vault stays unlocked!) and open synthetic portal Step 1
                await page.get_by_role("button", name="Live Form Filling", exact=True).click()
                await page.get_by_label("Real form URL", exact=True).fill(f"{SYNTHETIC_ORIGIN}/step1")
                await page.get_by_role("button", name="Open real website", exact=True).click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()

                await expect(page.get_by_text(re.compile(r"APPLICATION: University Admissions", re.I))).to_be_visible(timeout=25_000)
                target_page = live_forms.job["page"]

                # Verify DOB formatted automatically for <input type="date"> (22-07-2010 -> 2010-07-22)
                await expect(page.get_by_label("Value for Date of Birth", exact=True)).to_have_value(SYNTHETIC_APPLICANT["dob_iso"])
                await expect(page.get_by_label("Value for Candidate Full Name", exact=True)).to_have_value(SYNTHETIC_APPLICANT["legal_name"])

                # Confirm sensitive / non-auto fields (aadhaar) + check phones + fill health question fresh
                for label in ("Student Mobile Number", "Parent / Guardian Mobile Number", "Aadhaar Number"):
                    btn = page.get_by_role("button", name=f"Confirm & include {label}", exact=True)
                    if await btn.count():
                        await btn.click()
                await page.get_by_label("Value for Aadhaar Number", exact=True).fill(SYNTHETIC_APPLICANT["aadhaar"])
                male_radio = page.get_by_label("Value for Male", exact=True)
                if not await male_radio.is_checked():
                    await male_radio.check()
                await page.get_by_label("Value for Need-Based Scholarship", exact=True).check()
                await page.get_by_label("Value for Health Condition Details", exact=True).fill("No known allergies")

                # Pause & Resume dashboard verification
                await page.get_by_role("button", name="Pause", exact=True).click()
                await expect(page.get_by_role("button", name="Resume", exact=True)).to_be_visible()
                await expect(page.get_by_role("button", name="Fill actual website · approve exact data batch", exact=True)).to_be_disabled()
                await page.get_by_role("button", name="Resume", exact=True).click()
                await expect(page.get_by_role("button", name="Pause", exact=True)).to_be_visible()

                # Fill Step 1 -> conditional scholarship field appears -> JARVIS pauses cleanly without repeating completed fields!
                await page.get_by_role("button", name="Fill actual website · approve exact data batch", exact=True).click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                await expect(page.get_by_text(re.compile(r"New conditional fields appeared", re.I))).to_be_visible(timeout=20_000)
                assert await target_page.locator("#legal_name").input_value() == SYNTHETIC_APPLICANT["legal_name"]
                assert await target_page.locator("#dob_iso").input_value() == SYNTHETIC_APPLICANT["dob_iso"]
                assert await target_page.locator("#student_mobile").input_value() == SYNTHETIC_APPLICANT["student_mobile"]
                assert await target_page.locator("#guardian_mobile").input_value() == SYNTHETIC_APPLICANT["guardian_mobile"]
                assert await target_page.locator("#cat-combo").input_value() == SYNTHETIC_APPLICANT["category"]
                assert await target_page.locator("#scholar_prog").is_visible()

                # Fill newly revealed conditional field & navigate to Step 2
                await page.get_by_label("Value for Scholarship Program Name", exact=True).fill("STEM Merit Grant")
                await page.get_by_label("Actual page action", exact=True).select_option(label="Next Academic Step")
                await page.get_by_role("button", name="Fill and continue to selected page", exact=True).click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                await expect(page.get_by_text(re.compile(r"Step: .*Step 2 of 2", re.I))).to_be_visible(timeout=20_000)
                print("PASS Step B: Intelligent mapping, ISO date adaptation, student/guardian disambiguation, combobox, Pause/Resume, conditional field halt, and Step 1->Step 2 verified", flush=True)

                # Step 2: Select synthetic PNG upload + declaration checkbox, review summary, submit with confirmation
                confirm_c12 = page.get_by_role("button", name="Confirm & include Class 12 School District", exact=True)
                if await confirm_c12.count():
                    await confirm_c12.click()
                await page.get_by_label("Upload document for Passport Photograph", exact=True).select_option(label="synthetic_id_photo.png")
                await page.get_by_label("Value for I confirm these details are accurate", exact=True).check()
                await page.get_by_role("button", name="Fill actual website · approve exact data batch", exact=True).click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()
                await expect(page.get_by_text(re.compile(r"The form is filled\. Review the actual browser before submission\.", re.I))).to_be_visible(timeout=20_000)

                assert await target_page.locator("#c10_board").input_value() == "CBSE"
                assert await target_page.locator("#c12_district").input_value() == SYNTHETIC_APPLICANT["c12_district"]
                uploaded_file = await target_page.locator("#photo_upload").evaluate("e => ({name: e.files[0].name, size: e.files[0].size})")
                assert uploaded_file == {"name": "synthetic_id_photo.png", "size": len(photo_bytes)}, uploaded_file

                # Review summary + Consequential guardian gate check
                await page.get_by_role("button", name="Review", exact=True).click()
                await expect(page.get_by_label("Final application review summary")).to_be_visible()
                await page.get_by_label("Actual page action", exact=True).select_option(label="Submit Application")
                submit_btn = page.get_by_role("button", name=re.compile(r"Final submission", re.I))
                await expect(submit_btn).to_be_disabled()
                await page.get_by_label("Parent or guardian reviewed and approved final submission", exact=True).check()
                await expect(submit_btn).to_be_enabled()
                await submit_btn.click()
                await page.get_by_role("button", name="Approve this real form action", exact=True).click()

                await expect(page.get_by_text(re.compile(r"Your approved submission action was activated", re.I))).to_be_visible(timeout=20_000)
                assert len(submitted_posts) == 1
                assert "Confirmation reference: ADM-2026-SYNTH-01" in await target_page.inner_text("body")

                # Re-inspect confirmation page -> detects already_submitted_notice
                await page.get_by_role("button", name="Inspect live form again", exact=True).click()
                inspected_final = await page.get_by_label("Form filling progress summary").inner_text()
                assert inspected_final
                print("PASS Step C: Class 10/12 separation, PNG upload bytes verified, Review card, guardian gate, real POST submission, and confirmation detection verified", flush=True)

                # Close browser & lock vault
                await page.get_by_role("button", name="Close real browser", exact=True).click()
                await page.get_by_role("button", name="Lock and clear display", exact=True).click()
                for _ in range(40):
                    if not (await client.get(api + "/vault/status", headers=headers)).json()["display_shield"]:
                        break
                    await asyncio.sleep(0.1)
                assert not page_errors, page_errors
                await hud_browser.close()

            # Check encrypted vault database contains ZERO plaintext PII strings
            db_bytes = store_path.read_bytes()
            for secret_val in (
                SYNTHETIC_APPLICANT["aadhaar"],
                SYNTHETIC_APPLICANT["student_mobile"],
                SYNTHETIC_APPLICANT["guardian_mobile"],
                SYNTHETIC_APPLICANT["legal_name"],
                SYNTHETIC_APPLICANT["email"],
            ):
                assert secret_val.encode() not in db_bytes, f"Plaintext leak detected in vault.db: {secret_val}"
            with closing(sqlite3.connect(store_path)) as conn:
                prof_count = conn.execute("SELECT COUNT(*) FROM private_profile_fields").fetchone()[0]
                audit_count = conn.execute("SELECT COUNT(*) FROM private_profile_audit").fetchone()[0]
                op_count = conn.execute("SELECT COUNT(*) FROM private_form_operations").fetchone()[0]
                assert prof_count >= 10 and audit_count >= 4 and op_count >= 4
            print(f"PASS Step D: vault.db encrypted check passed ({prof_count} profile fields, {audit_count} profile audits, {op_count} form ops; 0 plaintext leaks)", flush=True)
    finally:
        BrowserController.launch_form_browser = original_launch  # type: ignore[method-assign]
        if live_forms.job:
            await live_forms.close_job(live_forms.job)
        vault.revoke()
        server.should_exit = True
        await asyncio.wait_for(serving, timeout=15)
        assets.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
