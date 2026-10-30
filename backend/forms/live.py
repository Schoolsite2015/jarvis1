"""Real, visible browser forms with private documents and exact data-bound actions."""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import mimetypes
import re
import secrets
import socket
import time
import uuid
from typing import Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.computer_use.browser import BrowserController
from backend.forms.live_schema import INSPECT, normalize, target_url
from backend.security import private_mode
from backend.security.kill_switch import kill_switch
from backend.vault.crypto import VaultError
from backend.vault.documents import PrivateDocuments
from backend.vault.service import VaultService, digest


class LiveForms:
    def __init__(self) -> None:
        self.job: dict[str, Any] | None = None
        self.plans: dict[str, dict[str, Any]] = {}
        self.lock = asyncio.Lock()
        self.headless = False

    def check(self) -> None:
        if kill_switch.is_halted:
            raise VaultError("Emergency stop active")

    @staticmethod
    async def public_host(hostname: str) -> bool:
        try:
            addresses = await asyncio.to_thread(socket.getaddrinfo, hostname, 443, type=socket.SOCK_STREAM)
            return bool(addresses) and all(ipaddress.ip_address(address[4][0]).is_global for address in addresses)
        except (OSError, ValueError):
            return False

    def owned(self, client: str, args: dict[str, str]) -> dict[str, Any]:
        job = self.job
        if (not job or job["id"] != args.get("session_id") or job["client"] != client
                or not hmac.compare_digest(job["access_hash"], digest(args.get("session_access", "")))):
            raise VaultError("Live browser session unavailable")
        return job

    async def step(self, work: Any, timeout: float = 15) -> Any:
        task = asyncio.ensure_future(work)
        deadline = time.monotonic() + timeout
        try:
            while not task.done():
                self.check()
                if time.monotonic() >= deadline:
                    raise VaultError("Live browser operation timed out; inspect before retrying")
                await asyncio.wait({task}, timeout=0.05)
            return await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def open(self, vault: VaultService, client: str, capability: str, url: str, operation: str) -> dict[str, Any]:
        async with self.lock:
            self.check()
            lease = vault.active(client, capability)
            url, origin = target_url(url)
            if not await self.public_host(urlsplit(url).hostname or ""):
                raise VaultError("Live form requires a publicly resolved HTTPS host")
            if self.job:
                raise VaultError("Close the previous owned form browser before opening another")
            session_id, access = uuid.uuid4().hex, secrets.token_urlsafe(32)
            browser_client, browser_cap = uuid.uuid4().hex, secrets.token_urlsafe(32)
            with private_mode.mutex:
                vault.store.claim_display(browser_client, digest(browser_cap))
                vault.displays[browser_client] = digest(browser_cap)
                private_mode.clients.add(browser_client)
            controller = BrowserController(profile_dir=vault.store.path.parent / "browser_runtime", allowlist={urlsplit(url).hostname or ""}, headless=self.headless)
            job: dict[str, Any] = {"id": session_id, "client": client, "access_hash": digest(access), "identity": lease["identity"],
                "vault": vault, "display_client": browser_client, "display_cap": browser_cap, "origin": origin, "url": url,
                "controller": controller, "browser": None, "context": None, "page": None, "deadline": time.monotonic() + 1800,
                "allow_navigation": True, "allow_post": False, "blocked": 0, "status": "opening", "verified": None, "operation": operation, "uploads": {}}
            job["close_lock"] = asyncio.Lock()
            job["initial_resources"] = True
            job["resource_urls"] = set()
            job["public_hosts"] = {urlsplit(url).hostname: True}
            self.job = job
            try:
                browser, context = await self.step(controller.launch_form_browser())
                job.update(browser=browser, context=context)

                async def route(request: Any) -> None:
                    candidate = request.request
                    parsed = urlsplit(candidate.url)
                    same = parsed.scheme + "://" + (parsed.hostname or "") == origin and parsed.port in (None, 443) and not parsed.username and not parsed.password
                    navigation = candidate.is_navigation_request()
                    static = (parsed.scheme == "https" and parsed.port in (None, 443) and not parsed.username and not parsed.password
                        and candidate.method == "GET" and candidate.resource_type in {"stylesheet", "script", "font", "image"} and not navigation)
                    if not same and static and not kill_switch.is_halted:
                        host = parsed.hostname or ""
                        if host not in job["public_hosts"]:
                            job["public_hosts"][host] = await self.public_host(host)
                        if job["public_hosts"][host] and (job["initial_resources"] or candidate.url in job["resource_urls"]):
                            job["resource_urls"].add(candidate.url)
                            safe_headers = {key: value for key, value in candidate.headers.items() if key.lower() not in {"referer", "cookie", "authorization"}}
                            await request.continue_(headers=safe_headers)
                            return
                    permitted = (same and not kill_switch.is_halted and (candidate.method in {"GET", "HEAD", "OPTIONS"} or job["allow_post"])
                        and (not navigation or job["allow_navigation"]))
                    if permitted:
                        await request.continue_()
                    else:
                        job["blocked"] += 1
                        await request.abort()

                await context.route("**/*", route)
                await context.route_web_socket("**/*", lambda socket: socket.close())
                page = await context.new_page()
                job["page"] = page
                await self.step(page.goto(url, wait_until="domcontentloaded", timeout=25_000), 27)
                await self.step(page.wait_for_load_state("load", timeout=10_000), 12)
                job["initial_resources"] = False
                job["allow_navigation"] = False
                job["status"] = "ready"
                job["watchdog"] = asyncio.create_task(self.watch(job))
                result = await self.inspect(job)
                return {"session_id": session_id, "session_access": access, **result}
            except BaseException:
                await self.close_job(job)
                raise

    async def watch(self, job: dict[str, Any]) -> None:
        while self.job is job:
            await asyncio.sleep(0.1)
            if kill_switch.is_halted or time.monotonic() > job["deadline"] or job["page"].is_closed():
                await self.close_job(job)
                return

    async def close_job(self, job: dict[str, Any]) -> bool:
        async with job["close_lock"]:
            if job["status"] == "closed":
                return True
            return await self._close_job(job)

    async def _close_job(self, job: dict[str, Any]) -> bool:
        job["allow_post"] = False
        job["allow_navigation"] = False
        try:
            if job.get("context"):
                await asyncio.wait_for(job["context"].close(), timeout=5)
            if job.get("browser"):
                await asyncio.wait_for(job["browser"].close(), timeout=5)
                if job["browser"].is_connected():
                    raise VaultError("Browser closure unconfirmed")
            await job["controller"].close()
            vault = job["vault"]
            with private_mode.mutex:
                client = job["display_client"]
                vault.store.clear_display(client, digest(job["display_cap"]))
                vault.displays.pop(client, None)
                private_mode.clients.discard(client)
            job["status"] = "closed"
            if self.job is job:
                self.job = None
            self.plans.clear()
            return True
        except Exception:
            job["status"] = "close_unconfirmed"
            return False

    async def close(self, client: str, args: dict[str, str]) -> dict[str, Any]:
        job = self.owned(client, args)
        return {"closed": await self.close_job(job)}

    async def inspect(self, job: dict[str, Any]) -> dict[str, Any]:
        self.check()
        page = job["page"]
        if not page or page.is_closed():
            raise VaultError("Live browser closed")
        parsed = urlsplit(page.url)
        if parsed.scheme + "://" + (parsed.hostname or "") != job["origin"]:
            raise VaultError("Browser left the exact authorized origin; manual handling required")
        result = normalize(await self.step(page.evaluate(INSPECT)), page.url)
        job["url"] = page.url
        return {**result, "status": job["status"], "blocked_requests": job["blocked"], "message": "Provide documents or missing values only for the fields shown. Passwords, OTP, CAPTCHA and payments stay with you."}

    @staticmethod
    def seal(lease: dict[str, Any], identifier: str, payload: Any) -> dict[str, bytes]:
        nonce = secrets.token_bytes(12)
        aad = json.dumps(["jarvis-live-form-1", lease["identity"], identifier]).encode()
        return {"nonce": nonce, "cipher": AESGCM(bytes(lease["key"])).encrypt(nonce, json.dumps(payload).encode(), aad)}

    @staticmethod
    def unseal(lease: dict[str, Any], identifier: str, envelope: dict[str, Any]) -> Any:
        try:
            aad = json.dumps(["jarvis-live-form-1", lease["identity"], identifier]).encode()
            return json.loads(AESGCM(bytes(lease["key"])).decrypt(envelope["nonce"], envelope["cipher"], aad))
        except Exception as exc:
            raise VaultError("Private form plan integrity check failed") from exc

    def checked_seal(self, vault: VaultService, client: str, capability: str, identifier: str, payload: Any) -> dict[str, bytes]:
        with private_mode.mutex:
            return self.seal(vault.active(client, capability), identifier, payload)

    async def read(self, page: Any, field: dict[str, Any]) -> Any:
        element = page.locator("input,textarea,select").nth(field["index"])
        if field["type"] in {"checkbox", "radio"}:
            return await self.step(element.is_checked())
        if field["type"] == "file":
            return await self.step(element.evaluate("async e => { const out=[]; for (const f of Array.from(e.files || [])) { if(f.size>10485760) throw Error(); const hash=await crypto.subtle.digest('SHA-256',await f.arrayBuffer()); out.push({name:f.name,size:f.size,sha256:Array.from(new Uint8Array(hash)).map(v=>v.toString(16).padStart(2,'0')).join('')}); } return out; }"))
        return await self.step(element.input_value())

    async def prepare(self, vault: VaultService, client: str, capability: str, args: dict[str, str]) -> dict[str, Any]:
        async with self.lock:
            lease = vault.active(client, capability)
            job = self.owned(client, args)
            self.plans = {identifier: draft for identifier, draft in self.plans.items() if not draft["used"] and draft.get("lease_id") == lease["id"]}
            if job["identity"] != lease["identity"] or len(self.plans) >= 10:
                raise VaultError("Live plan unavailable or capacity reached; re-open the workflow")
            inspection = await self.inspect(job)
            if inspection["handoff_required"]:
                raise VaultError("Complete CAPTCHA or OTP yourself, then inspect again")
            mappings = json.loads(args.get("mappings", "[]"))
            mode = args.get("mode", "fill")
            if mode not in {"fill", "next", "submit", "back"} or not isinstance(mappings, list) or len(mappings) > 40:
                raise VaultError("Invalid live form action")
            if mode == "submit" and mappings:
                raise VaultError("Final submission requires a separate action after filling and review")
            selected = []
            seen = set()
            for mapping in mappings:
                if not isinstance(mapping, dict) or set(mapping) - {"field_id", "value", "document_id", "source_quote"}:
                    raise VaultError("Invalid live field mapping")
                field = next((f for f in inspection["fields"] if f["field_id"] == mapping.get("field_id")), None)
                if not field or field["blocked_reason"] or field["field_id"] in seen:
                    raise VaultError("Protected, duplicate or stale field selection")
                seen.add(field["field_id"])
                value = mapping.get("value", "")
                if not isinstance(value, (str, bool)) or len(str(value)) > 2048:
                    raise VaultError("Invalid field value")
                if field["type"] in {"checkbox", "radio"} and not isinstance(value, bool):
                    raise VaultError("Choose an explicit checked state")
                if field["type"] == "radio" and value is not True:
                    raise VaultError("Select the desired radio choice instead of unchecking one")
                document_id = mapping.get("document_id", "")
                file_hash = ""
                if field["type"] == "file":
                    document = PrivateDocuments(vault).read(client, capability, document_id)
                    file_hash = document["sha256"]
                    value = document["name"]
                elif document_id:
                    document = PrivateDocuments(vault).read(client, capability, document_id)
                    file_hash = document["sha256"]
                if field["type"] == "select":
                    matches = [o["value"] for o in field["options"] if not o["disabled"] and (o["value"] == value or o["label"].casefold() == str(value).casefold())]
                    if len(matches) != 1:
                        raise VaultError("Select one actual dropdown option")
                    value = matches[0]
                selected.append({"field": field, "value": value, "document_id": document_id, "file_hash": file_hash})
            action = None
            if mode in {"next", "submit"}:
                action = next((a for a in inspection["actions"] if a["action_id"] == args.get("action_id")), None)
                if not action:
                    raise VaultError("Choose an actual visible page action")
                if re.search(r"\b(?:pay|payment|purchase|checkout|delete|destroy|erase|reset|login|signin)\b|sign\s*in|log\s*in|close\s+account", action["label"], re.I):
                    raise VaultError("Payments, authentication and destructive controls require manual handling")
                final = bool(re.search(r"submit|register|send|finish|complete|apply|confirm|pay|purchase|agree|declar", action["label"], re.I))
                if mode == "next" and final:
                    raise VaultError("This action requires a separate final-submission approval")
                if action["href"] and not action["href"].startswith(job["origin"] + "/"):
                    raise VaultError("Navigation outside the authorized origin is not allowed")
            if mode == "fill" and not selected:
                raise VaultError("Select fields or documents to fill")
            identifier = uuid.uuid4().hex
            submission_values = []
            if mode in {"next", "submit"}:
                if (mode == "submit" or (action and action["tag"] != "a")) and any(f["blocked_reason"].startswith("Protected") for f in inspection["fields"]):
                    raise VaultError("Protected fields require the user to submit manually")
                for field in inspection["fields"]:
                    if not field["blocked_reason"]:
                        element = job["page"].locator("input,textarea,select").nth(field["index"])
                        if mode == "submit" and not await element.evaluate("e=>!e.validity || e.validity.valid"):
                            raise VaultError("Resolve every browser validation error before submission")
                        value = await self.read(job["page"], field)
                        if field["type"] == "file" and value and value != [job["uploads"].get(field["field_id"])]:
                            raise VaultError("Select file bytes through the private vault before submitting")
                        submission_values.append({"field": field, "value": value})
            payload = {"session_id": job["id"], "schema_hash": inspection["schema_hash"], "url": inspection["url"], "mode": mode, "selected": selected, "action": action, "lease_id": lease["id"], "submission_values": submission_values}
            envelope = self.checked_seal(vault, client, capability, identifier, payload)
            plan_hash = hashlib.sha256(envelope["nonce"] + envelope["cipher"]).hexdigest()
            self.plans[identifier] = {**envelope, "plan_hash": plan_hash, "client": client, "lease_id": lease["id"], "used": False}
            return {"plan_id": identifier, "plan_hash": plan_hash, "lease_id": lease["id"]}

    async def plan(self, vault: VaultService, client: str, capability: str, args: dict[str, str], operation: str | None = None) -> dict[str, Any]:
        async with self.lock:
            lease = vault.active(client, capability)
            job = self.owned(client, args)
            draft = self.plans.get(args["plan_id"])
            if not draft or draft["used"] or draft["client"] != client or draft["plan_hash"] != args["plan_hash"]:
                raise VaultError("Live form action consumed, changed or expired")
            with private_mode.mutex:
                plan = self.unseal(vault.active(client, capability), args["plan_id"], draft)
            if plan["lease_id"] != lease["id"] or args["lease_id"] != lease["id"] or plan["session_id"] != job["id"]:
                raise VaultError("Private session changed; review the live form again")
            current = await self.inspect(job)
            if current["schema_hash"] != plan["schema_hash"]:
                raise VaultError("Live form changed; inspect again and remap its actual fields")
            if not operation:
                return {"description": "Authorize this exact data batch and action on the real website. Fields, file bytes and page transitions may transmit to this origin. Submission is a separate explicitly selected action.",
                    "origin": job["origin"], "mode": plan["mode"], "count": len(plan["selected"]),
                    "private_preview": [{"field_id": m["field"]["field_id"], "label": m["field"]["label"], "value": m["value"], "document_id": m.get("document_id", ""), "file_hash": m.get("file_hash", ""), "declaration": m["field"]["declaration"]} for m in [*plan["selected"], *[old for old in plan["submission_values"] if old["field"]["field_id"] not in {new["field"]["field_id"] for new in plan["selected"]}]]],
                    "action_label": plan["action"]["label"] if plan["action"] else plan["mode"]}
            page = job["page"]
            before = [{"field_id": m["field"]["field_id"], "value": await self.read(page, m["field"])} for m in plan["selected"]]
            for selected in plan["submission_values"]:
                if await self.read(page, selected["field"]) != selected["value"]:
                    raise VaultError("Submission data changed; review the exact current contents again")
            claim = self.checked_seal(vault, client, capability, operation, {"plan": plan, "before": before, "state": "claimed_before_browser_action"})
            with vault.store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("CREATE TABLE IF NOT EXISTS private_form_operations(id TEXT PRIMARY KEY, plan_id TEXT UNIQUE, nonce BLOB, cipher BLOB, result_nonce BLOB, result_cipher BLOB)")
                if connection.execute("SELECT COUNT(*) FROM private_form_operations").fetchone()[0] >= 500:
                    raise VaultError("Private form operation capacity reached")
                connection.execute("INSERT INTO private_form_operations(id,plan_id,nonce,cipher) VALUES(?,?,?,?)", (operation, args["plan_id"], claim["nonce"], claim["cipher"]))
                vault.active(client, capability)
            draft["used"] = True
            job["verified"] = None
            blocked_before = job["blocked"]
            results = []
            try:
                job["allow_post"] = any(m["field"]["type"] == "file" for m in plan["selected"])
                for mapping in plan["selected"]:
                    vault.active(client, capability)
                    fresh = await self.inspect(job)
                    if fresh["schema_hash"] != plan["schema_hash"]:
                        raise VaultError("Form changed during the batch; completed actions will not be repeated")
                    field = mapping["field"]
                    element = page.locator("input,textarea,select").nth(field["index"])
                    if field["type"] == "file":
                        doc = PrivateDocuments(vault).read(client, capability, mapping["document_id"])
                        if doc["sha256"] != mapping["file_hash"]:
                            raise VaultError("Selected upload document changed")
                        await self.step(element.set_input_files({"name": doc["name"], "mimeType": mimetypes.guess_type(doc["name"])[0] or "application/octet-stream", "buffer": doc["data"]}))
                        actual = await self.read(page, field)
                        expected_file = {"name": doc["name"], "size": len(doc["data"]), "sha256": doc["sha256"]}
                        verified = actual == [expected_file]
                        if verified:
                            job["uploads"][field["field_id"]] = expected_file
                    elif field["type"] in {"checkbox", "radio"}:
                        await self.step(element.set_checked(mapping["value"]))
                        verified = await self.read(page, field) == mapping["value"]
                    elif field["type"] == "select":
                        await self.step(element.select_option(value=mapping["value"]))
                        verified = await self.read(page, field) == mapping["value"]
                    else:
                        date_text = (field["type"] == "text" and re.search(r"date|birth|\bdob\b", field["label"] + " " + field["name"], re.I)
                            and re.fullmatch(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}", mapping["value"]))
                        if date_text:
                            # Text-backed calendar widgets commonly update on keyup,
                            # then normalize on blur. Use real keyboard events and
                            # verify after blur, rather than bypassing their model.
                            await self.step(element.fill(""))
                            await self.step(element.press_sequentially(mapping["value"], delay=15))
                            await self.step(element.press("Tab"))
                        else:
                            await self.step(element.fill(mapping["value"]))
                        verified = await self.read(page, field) == mapping["value"]
                    validation = await self.step(element.evaluate("e => ({valid:!e.validity || e.validity.valid,message:e.validationMessage || '',ariaInvalid:e.getAttribute('aria-invalid')==='true'})"))
                    results.append({"field_id": field["field_id"], "verified": verified, **validation})
                    if not verified:
                        raise VaultError("A field failed independent read-back; inspect before continuing")
                for mapping in plan["selected"]:
                    expected = [job["uploads"].get(mapping["field"]["field_id"])] if mapping["field"]["type"] == "file" else mapping["value"]
                    if await self.read(page, mapping["field"]) != expected:
                        for checked in results:
                            if checked["field_id"] == mapping["field"]["field_id"]:
                                checked["verified"] = False
                                checked["message"] = "The website changed this value after input. Review its actual format before another batch."
                        raise VaultError("Final field read-back changed")
                for field in current["fields"]:
                    if not field["blocked_reason"]:
                        element = page.locator("input,textarea,select").nth(field["index"])
                        validation = await self.step(element.evaluate("e=>({valid:!e.validity||e.validity.valid,message:e.validationMessage||'',ariaInvalid:e.getAttribute('aria-invalid')==='true'})"))
                        if not validation["valid"] or validation["ariaInvalid"]:
                            previous = next((r for r in results if r["field_id"] == field["field_id"]), None)
                            if previous:
                                previous.update(validation)
                            else:
                                results.append({"field_id": field["field_id"], "verified": False, **validation})
                valid = all(r["valid"] and not r["ariaInvalid"] for r in results)
                if plan["mode"] in {"next", "submit", "back"}:
                    if not valid and (plan["mode"] == "submit" or (plan["mode"] == "next" and plan["action"]["tag"] != "a")):
                        raise VaultError("Correct validation errors before continuing")
                    if (await self.inspect(job))["schema_hash"] != plan["schema_hash"]:
                        raise VaultError("The website changed its fields or action; inspect and approve again")
                    for previous in plan["submission_values"]:
                        mapped = next((m for m in plan["selected"] if m["field"]["field_id"] == previous["field"]["field_id"]), None)
                        expected = previous["value"] if mapped is None else [job["uploads"].get(mapped["field"]["field_id"])] if mapped["field"]["type"] == "file" else mapped["value"]
                        if await self.read(page, previous["field"]) != expected:
                            raise VaultError("The website changed an approved value; review before transmitting")
                    job["allow_navigation"] = True
                    job["allow_post"] = plan["mode"] in {"next", "submit"} and plan["action"]["tag"] != "a"
                    if plan["mode"] == "back":
                        await self.step(page.go_back(wait_until="domcontentloaded"))
                    else:
                        action = plan["action"]
                        controls = page.locator("button,input[type=submit],a[href]")
                        handles = await controls.element_handles()
                        visible = [h for h in handles if await h.is_visible() and await h.is_enabled()][:80]
                        if action["index"] >= len(visible):
                            raise VaultError("Page action changed")
                        await self.step(visible[action["index"]].click())
                        await self.step(page.wait_for_load_state("domcontentloaded"))
                    changed = False
                    for _ in range(50):
                        fresh = await self.inspect(job)
                        if fresh["url"] != plan["url"] or fresh["schema_hash"] != plan["schema_hash"]:
                            changed = True
                            break
                        await asyncio.sleep(0.1)
                    job["status"] = ("submission_action_executed_review_site_result" if plan["mode"] == "submit" else "page_changed" if changed else "no_page_transition_detected")
                else:
                    job["status"] = "filled_verify_application_state" if valid else "needs_correction"
                job["verified"] = self.checked_seal(vault, client, capability, job["id"], {"plan": plan, "results": results})
                result = {"status": job["status"], "fields": results, "blocked_requests": job["blocked"] - blocked_before,
                    "message": "Actual DOM values checked. Review the real browser. No final submission occurred." if plan["mode"] != "submit" else "The exact approved submission control was activated; confirm acceptance on the website. No success receipt is inferred."}
            except Exception:
                job["status"] = "needs_correction" if any(not r["valid"] or r["ariaInvalid"] for r in results) else "interrupted_no_automatic_retry"
                result = {"status": job["status"], "fields": results, "message": "Action interrupted or unsupported. Inspect the actual browser and correct/reinspect before a new explicit batch. Completed actions will not be replayed."}
            finally:
                job["allow_navigation"] = False
                job["allow_post"] = False
            final = self.checked_seal(vault, client, capability, operation, result)
            with vault.store.connect() as connection:
                connection.execute("UPDATE private_form_operations SET result_nonce=?,result_cipher=? WHERE id=?", (final["nonce"], final["cipher"], operation))
            self.check()
            return result


live_forms = LiveForms()
