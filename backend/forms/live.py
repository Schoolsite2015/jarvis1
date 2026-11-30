"""Real, visible browser forms with private documents, vault profile mapping, and exact data-bound actions."""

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
from contextlib import suppress
from typing import Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.computer_use.browser import BrowserController
from backend.forms.live_schema import INSPECT, normalize, target_url
from backend.forms.mapper import format_date_for_field, map_form_fields, match_option
from backend.forms.validator import is_consequential_application, validate_planned_mappings
from backend.security import private_mode
from backend.security.kill_switch import kill_switch
from backend.vault.crypto import VaultError
from backend.vault.documents import PrivateDocuments
from backend.vault.profile import PrivateProfile, mask_value
from backend.vault.service import VaultService, digest
from backend.vault.store import fingerprint


def _same_site_host(candidate_host: str, authorized_host: str) -> bool:
    cand = (candidate_host or "").lower()
    auth = (authorized_host or "").lower()
    if not cand or not auth:
        return False
    return cand == auth or cand == f"www.{auth}" or auth == f"www.{cand}"


def _build_field_trace(
    inspection: dict[str, Any],
    mapping: dict[str, Any] | None = None,
    execution_results: list[dict[str, Any]] | None = None,
    actions_tried: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Build strictly masked, non-PII per-field trace rows for HUD display and evidence logs."""
    map_by_id = {str(m.get("field_id", "")): m for m in (mapping or {}).get("mappings", [])}
    exec_by_id = {str(r.get("field_id", "")): r for r in (execution_results or [])}
    tried = actions_tried or {}
    trace: list[dict[str, Any]] = []

    for frame in inspection.get("cross_origin_iframes") or []:
        trace.append({
            "field_id": f"iframe-{frame.get('frame_index', 0)}",
            "label": frame.get("title") or f"Embedded frame ({frame.get('src_origin', 'external')})",
            "input_type": "cross-origin iframe",
            "mapped_vault_field": "no match",
            "masked_preview": "",
            "action_tried": "blocked",
            "result": "blocked",
            "reason": f"Cross-origin iframe at {frame.get('src_origin', 'external')} cannot be read or filled automatically due to browser same-origin isolation.",
        })

    for field in inspection.get("fields", []):
        fid = str(field.get("field_id", ""))
        m = map_by_id.get(fid)
        ex = exec_by_id.get(fid)
        mapped_key = "no match"
        if m:
            mapped_key = (
                m.get("vault_field_key")
                or (f"document:{m.get('doc_type') or 'file'}" if m.get("document_id") else "")
                or ("consent_checkbox" if field.get("declaration") else "no match")
            )
        masked_val = ""
        if m:
            if m.get("sensitive") or re.search(r"aadhaar|apaar|passport|income", str(field.get("label", "")), re.I):
                masked_val = str(m.get("masked_value") or "****")
            elif m.get("proposed_value") not in ("", None):
                raw_s = str(m.get("proposed_value"))
                masked_val = mask_value(raw_s, sensitive=True) if mapped_key != "no match" else "****"

        if field.get("blocked_reason"):
            result_state = "skipped"
            reason = str(field["blocked_reason"])
            act = "skipped"
        elif ex is not None:
            ok = bool(ex.get("verified")) and bool(ex.get("valid", True)) and not bool(ex.get("ariaInvalid"))
            result_state = "filled" if ok else "failed"
            act = str(ex.get("action_tried") or tried.get(fid) or "fill")
            reason = (
                "Filled and verified in DOM"
                if ok
                else str(ex.get("message") or ("Failed DOM read-back verification" if not ex.get("verified") else "Website validation error"))
            )
        elif m:
            st = m.get("status")
            act = tried.get(fid, "pending_fill" if st == "auto_mapped" else "none")
            if st == "already_filled":
                result_state = "filled"
                reason = "Already filled and verified in current session"
            elif st == "auto_mapped":
                result_state = "planned"
                reason = "Auto-matched from Personal Vault; ready for fill approval"
            elif st == "needs_confirmation":
                result_state = "skipped"
                reason = str(m.get("reason") or "Requires explicit confirmation before filling")
            elif st == "ambiguous":
                result_state = "skipped"
                reason = str(m.get("reason") or "Ambiguous match; choose a specific value or option")
            elif st == "interest_not_qualification":
                result_state = "skipped"
                reason = str(m.get("reason") or "Explored exam not used as qualification proof")
            else:
                result_state = "skipped"
                reason = str(m.get("reason") or "No matching verified value in Personal Vault")
        else:
            result_state = "skipped"
            act = "none"
            reason = "No matching value in Personal Vault"

        trace.append({
            "field_id": fid,
            "label": str(field.get("label") or field.get("name") or fid),
            "input_type": str(field.get("type") or "text"),
            "mapped_vault_field": mapped_key,
            "masked_preview": masked_val,
            "action_tried": act,
            "result": result_state,
            "reason": reason,
        })
    return trace


def _compute_blocker(
    *,
    inspection: dict[str, Any] | None,
    mapping: dict[str, Any] | None,
    vault_empty: bool,
    filled_count: int,
    has_pending_approval: bool = False,
) -> tuple[str, str]:
    """Return plain-English blocker code & message when nothing has been filled."""
    if not inspection:
        return "no_inspection", "Website not inspected yet."
    if inspection.get("handoff_required"):
        if inspection.get("handoff_reason") == "login_required" or inspection.get("login_required"):
            return (
                "login_required",
                "Login required: sign in inside the visible JARVIS browser window. Waiting automatically to inspect and fill once the form loads.",
            )
        return (
            "captcha_or_otp",
            "CAPTCHA or OTP required: complete the verification in the visible JARVIS browser window. Waiting automatically to continue.",
        )
    cross = inspection.get("cross_origin_iframes") or []
    editable = [
        f
        for f in inspection.get("fields", [])
        if not f.get("blocked_reason")
    ]
    if not editable:
        if cross:
            origins = ", ".join(sorted({str(c.get("src_origin", "external")) for c in cross}))
            return (
                "cross_origin_iframe",
                f"Embedded cross-origin iframe detected ({origins}): browser security blocks automated reading/filling inside external frames. Complete that embedded form manually.",
            )
        return (
            "no_fields_found",
            "No fillable form fields found on this page. Wait for dynamic fields to load or navigate to the form step and click Inspect live form again.",
        )
    if filled_count > 0:
        return "none", ""
    if has_pending_approval:
        return (
            "approval_pending",
            "Approval pending: review the planned fields in the confirmation dialog and click 'Approve this real form action' to start filling.",
        )
    if vault_empty:
        return (
            "vault_empty",
            "Personal Vault is empty: add your profile details in Personal Vault Intake (or upload a document), or enter field values directly below.",
        )
    counts = (mapping or {}).get("counts") or {}
    if counts.get("auto_mapped", 0) == 0 and counts.get("needs_confirmation", 0) == 0:
        return (
            "mapping_failed",
            "Mapping failed: 0 fields on this page matched your Personal Vault records. Enter values manually below or save them to Personal Vault.",
        )
    return "none", ""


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
        if (
            not job
            or job["id"] != args.get("session_id")
            or job["client"] != client
            or not hmac.compare_digest(job["access_hash"], digest(args.get("session_access", "")))
        ):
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
            origin_parsed = urlsplit(origin)
            origin_host = origin_parsed.hostname or ""
            origin_port = urlsplit(url).port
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
            host_variants = {origin_host} if origin_host else set()
            if origin_host.startswith("www."):
                host_variants.add(origin_host[4:])
            elif origin_host:
                host_variants.add(f"www.{origin_host}")
            controller = BrowserController(
                profile_dir=vault.store.path.parent / "browser_runtime",
                allowlist=host_variants,
                headless=self.headless,
            )
            job: dict[str, Any] = {
                "id": session_id,
                "client": client,
                "access_hash": digest(access),
                "identity": lease["identity"],
                "vault": vault,
                "display_client": browser_client,
                "display_cap": browser_cap,
                "origin": origin,
                "origin_port": origin_port,
                "url": url,
                "controller": controller,
                "browser": None,
                "context": None,
                "page": None,
                "deadline": time.monotonic() + 1800,
                "allow_navigation": True,
                "allow_post": False,
                "allow_postback": False,
                "blocked": 0,
                "status": "opening",
                "workflow_step": "opening",
                "paused": False,
                "user_paused": False,
                "handoff_active": False,
                "verified": None,
                "operation": operation,
                "uploads": {},
                "filled_fields": {},
                "session_history": {},
                "submitted_signatures": set(),
                "last_inspection": None,
                "last_mapping": None,
                "last_trace": [],
                "blocker_code": "",
                "blocker_message": "",
            }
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
                    port_ok = parsed.port == origin_port or (parsed.port in (None, 443) and origin_port in (None, 443))
                    same = (
                        parsed.scheme == origin_parsed.scheme
                        and _same_site_host(parsed.hostname or "", origin_host)
                        and port_ok
                        and not parsed.username
                        and not parsed.password
                    )
                    navigation = candidate.is_navigation_request()
                    static = (
                        parsed.scheme in {origin_parsed.scheme, "https"}
                        and port_ok
                        and not parsed.username
                        and not parsed.password
                        and candidate.method == "GET"
                        and candidate.resource_type in {"stylesheet", "script", "font", "image"}
                        and not navigation
                    )
                    if not same and static and not kill_switch.is_halted:
                        host = parsed.hostname or ""
                        if host not in job["public_hosts"]:
                            job["public_hosts"][host] = await self.public_host(host)
                        if job["public_hosts"][host] and (job["initial_resources"] or candidate.url in job["resource_urls"]):
                            job["resource_urls"].add(candidate.url)
                            safe_headers = {
                                key: value
                                for key, value in candidate.headers.items()
                                if key.lower() not in {"referer", "cookie", "authorization"}
                            }
                            await request.continue_(headers=safe_headers)
                            return
                    in_handoff = bool(job.get("handoff_active")) and not bool(job.get("user_paused"))
                    postback_mode = bool(job.get("allow_postback"))
                    permitted = (
                        same
                        and not kill_switch.is_halted
                        and (candidate.method in {"GET", "HEAD", "OPTIONS"} or job["allow_post"] or in_handoff or postback_mode)
                        and (not navigation or job["allow_navigation"] or in_handoff or postback_mode)
                    )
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
                final_parsed = urlsplit(page.url)
                if final_parsed.scheme == origin_parsed.scheme and _same_site_host(final_parsed.hostname or "", origin_host):
                    job["origin"] = f"{final_parsed.scheme}://{final_parsed.hostname}"
                job["initial_resources"] = False
                job["allow_navigation"] = False
                job["status"] = "ready"
                job["workflow_step"] = "inspected"
                job["watchdog"] = asyncio.create_task(self.watch(job))
                result = await self._inspect_with_settle(job, max_wait=1.5)
                expires_in = vault.keepalive(client, capability, lease["id"])["expires_in"]
                return {"session_id": session_id, "session_access": access, "expires_in": expires_in, **result}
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
            job["workflow_step"] = "closed"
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

    async def _discover_combobox_options(self, job: dict[str, Any], raw: dict[str, Any]) -> None:
        page = job["page"]
        probed = 0
        for field in raw.get("fields", []):
            if probed >= 8:
                break
            if field.get("disabled") or field.get("options"):
                continue
            if not (field.get("is_custom_combobox") or (field.get("type") == "combobox" and not field.get("has_datalist"))):
                continue
            probed += 1
            try:
                element = await self._locate_field(page, field)
                await self.step(element.click(timeout=1500), 3)
                await asyncio.sleep(0.05)
                frame_idx = field.get("frame_index", -1)
                eval_script = """() => {
                  const clean = s => String(s || '').replace(/\\s+/g, ' ').trim().slice(0, 200);
                  const vis = el => !!(el && el.getClientRects && el.getClientRects().length > 0);
                  const nodes = Array.from(document.querySelectorAll('[role="option"], [role="listbox"] [data-value], ul[role="listbox"] > li')).filter(vis);
                  return nodes.slice(0, 150).map(o => ({
                    value: clean(o.getAttribute('data-value') || o.textContent),
                    label: clean(o.textContent),
                    disabled: o.getAttribute('aria-disabled') === 'true',
                  })).filter(o => o.label);
                }"""
                if frame_idx >= 0:
                    opts = await self.step(page.frames[frame_idx + 1].evaluate(eval_script) if frame_idx + 1 < len(page.frames) else asyncio.sleep(0, []), 3)
                else:
                    opts = await self.step(page.evaluate(eval_script), 3)
                if isinstance(opts, list) and opts:
                    field["options"] = opts
            except Exception:
                pass
            finally:
                with suppress(Exception):
                    await self.step(page.keyboard.press("Escape"), 2)
                    await self.step(page.evaluate("() => document.activeElement?.blur?.()"), 2)

    async def _inspect_with_settle(self, job: dict[str, Any], max_wait: float = 1.5) -> dict[str, Any]:
        result = await self.inspect(job)
        deadline = time.monotonic() + max_wait
        while not result["fields"] and not result["handoff_required"] and time.monotonic() < deadline:
            await asyncio.sleep(0.2)
            result = await self.inspect(job)
        prev_hash = result["schema_hash"]
        while not result["handoff_required"] and time.monotonic() < deadline:
            await asyncio.sleep(0.2)
            nxt = await self.inspect(job)
            if nxt["schema_hash"] == prev_hash:
                return nxt
            prev_hash = nxt["schema_hash"]
            result = nxt
        return result

    async def inspect(self, job: dict[str, Any]) -> dict[str, Any]:
        self.check()
        page = job["page"]
        if not page or page.is_closed():
            raise VaultError("Live browser closed")
        parsed = urlsplit(page.url)
        job_origin_parsed = urlsplit(job["origin"])
        if parsed.scheme != job_origin_parsed.scheme or not _same_site_host(parsed.hostname or "", job_origin_parsed.hostname or ""):
            raise VaultError("Browser left the exact authorized origin; manual handling required")
        raw = await self.step(page.evaluate(INSPECT))
        if isinstance(raw, dict) and not raw.get("error") and not raw.get("handoff_required"):
            await self._discover_combobox_options(job, raw)
        result = normalize(raw, page.url)

        check_specs = [
            {
                "index": f["index"],
                "dom_index": f.get("dom_index", -1),
                "frame_index": f.get("frame_index", -1),
                "frame_local_index": f.get("frame_local_index", -1),
                "custom_combo_index": f.get("custom_combo_index", -1),
                "tag": f.get("tag", "input"),
                "type": f.get("type", "text"),
                "id": f.get("id", ""),
                "in_shadow": bool(f.get("in_shadow")),
                "has_datalist": bool(f.get("has_datalist")),
            }
            for f in result["fields"]
            if not f["blocked_reason"]
        ]
        presence = await self.step(
            page.evaluate(
                """specs => specs.map(s => {
                  let doc = document;
                  if (s.frame_index >= 0) {
                    const fr = document.querySelectorAll('iframe')[s.frame_index];
                    try { doc = fr?.contentDocument || null; } catch (_) { doc = null; }
                    if (!doc) return [s.index, false];
                  }
                  let e = null;
                  if (s.type === 'combobox' && !['input','textarea','select'].includes(s.tag)) {
                    if (s.id) e = doc.getElementById(s.id);
                    else e = doc.querySelectorAll('button[aria-haspopup="listbox"],[role="combobox"]:not(input):not(textarea):not(select),[aria-haspopup="listbox"]:not(input):not(textarea):not(select)')[s.custom_combo_index];
                    if (!e) return [s.index, false];
                    const txt = String(e.innerText || e.textContent || '').replace(/\\s+/g, ' ').trim();
                    const ph = String(e.getAttribute('data-placeholder') || '').trim();
                    const looksEmpty = !txt || txt === ph || /^(?:--\\s*|choose|select|pick)\\b/i.test(txt);
                    return [s.index, !looksEmpty];
                  }
                  if (s.frame_index >= 0) {
                    e = s.id ? doc.getElementById(s.id) : doc.querySelectorAll('input,textarea,select')[s.frame_local_index];
                  } else if (!s.in_shadow && s.dom_index >= 0) {
                    e = doc.querySelectorAll('input,textarea,select')[s.dom_index];
                  } else if (s.id) {
                    e = doc.getElementById(s.id);
                  }
                  if (!e || e.type === 'password' || ['disc','circle','square'].includes(getComputedStyle(e).getPropertyValue('-webkit-text-security'))) return [s.index, false];
                  if (e.type === 'checkbox' || e.type === 'radio') return [s.index, !!e.checked];
                  if (e.type === 'file') return [s.index, !!(e.files && e.files.length)];
                  if (s.type === 'combobox' && s.tag === 'input' && !s.has_datalist) {
                    if (e.value) return [s.index, true];
                    const box = e.closest('[data-value],[class*="control"],.field,.form-group,.form-field') || e.parentElement;
                    const sv = box?.querySelector('[data-selected-value],[data-selected],[class*="singleValue"],[class*="single-value"]');
                    return [s.index, !!(sv && sv.textContent && sv.textContent.trim())];
                  }
                  return [s.index, !!e.value];
                })""",
                check_specs,
            )
        )
        present = dict(presence)
        result["fields"] = [{**field, "has_value": bool(present.get(field["index"], False))} for field in result["fields"]]
        job["url"] = page.url
        job["last_inspection"] = result

        if result["handoff_required"]:
            job["handoff_active"] = True
            job["paused"] = True
            job["workflow_step"] = "handoff_required"
        elif job.get("handoff_active") and not job.get("user_paused"):
            job["handoff_active"] = False
            job["paused"] = False
            if job.get("workflow_step") == "handoff_required":
                job["workflow_step"] = "inspected"

        trace = _build_field_trace(result, job.get("last_mapping") if (job.get("last_mapping") or {}).get("url") == result["url"] else None)
        blocker_code, blocker_msg = _compute_blocker(
            inspection=result,
            mapping=job.get("last_mapping"),
            vault_empty=bool(job.get("vault_empty")),
            filled_count=len(job.get("filled_fields", {})),
        )
        job["last_trace"] = trace
        job["blocker_code"] = blocker_code
        job["blocker_message"] = blocker_msg
        return {
            **result,
            "status": job["status"],
            "workflow_step": job.get("workflow_step", "inspected"),
            "paused": bool(job.get("paused", False)),
            "handoff_active": bool(job.get("handoff_active", False)),
            "blocked_requests": job["blocked"],
            "field_trace": trace,
            "blocker_code": blocker_code,
            "blocker_message": blocker_msg,
            "message": (
                blocker_msg
                if blocker_msg and result.get("handoff_required")
                else "Provide documents or missing values only for the fields shown. Passwords, OTP, CAPTCHA and payments stay with you."
            ),
        }

    def pause(self, client: str, args: dict[str, str]) -> dict[str, Any]:
        job = self.owned(client, args)
        job["user_paused"] = True
        job["paused"] = True
        job["workflow_step"] = "paused"
        return self.dashboard_status(client, args)

    def resume(self, client: str, args: dict[str, str]) -> dict[str, Any]:
        job = self.owned(client, args)
        job["user_paused"] = False
        job["paused"] = False
        job["workflow_step"] = "awaiting_review" if job.get("last_mapping") else "inspected"
        return self.dashboard_status(client, args)

    def dashboard_status(self, client: str, args: dict[str, str], capability: str = "") -> dict[str, Any]:
        job = self.owned(client, args)
        inspection = job.get("last_inspection") or {}
        fields = [f for f in inspection.get("fields", []) if not f.get("blocked_reason")]
        mapping = job.get("last_mapping") or {}
        counts = mapping.get("counts") or {}
        file_fields = [f for f in fields if f.get("type") == "file"]
        uploaded_count = sum(1 for f in file_fields if f["field_id"] in job.get("uploads", {}))
        detected = counts.get("total_detected") or len(fields)
        auto_completed = counts.get("auto_mapped", 0) + counts.get("already_filled", 0)
        awaiting_conf = counts.get("needs_confirmation", 0)
        missing_count = counts.get("missing", 0) + counts.get("ambiguous", 0)
        filled_now = len(job.get("filled_fields", {}))
        progress = int(round(((auto_completed + filled_now) / max(1, detected)) * 100)) if detected else 0
        progress = min(100, progress)
        expires_in = None
        if capability and job.get("vault"):
            with suppress(Exception):
                expires_in = job["vault"].keepalive(client, capability)["expires_in"]
        return {
            "session_id": job["id"],
            "url": job.get("url", ""),
            "application_name": inspection.get("heading") or inspection.get("page_title") or job.get("origin", ""),
            "workflow_step": job.get("workflow_step", job.get("status", "ready")),
            "paused": bool(job.get("paused", False)),
            "handoff_required": bool(inspection.get("handoff_required", False)),
            "handoff_reason": str(inspection.get("handoff_reason", "")),
            "fields_detected": detected,
            "total_fields": detected,
            "auto_completed": auto_completed,
            "verified_in_dom": filled_now,
            "awaiting_confirmation": awaiting_conf,
            "missing_count": missing_count,
            "documents_uploaded": uploaded_count,
            "documents_required": len(file_fields),
            "validation_errors": len((job.get("last_validation") or {}).get("errors", [])),
            "progress_percent": progress,
            "blocked_requests": job.get("blocked", 0),
            "blocker_code": job.get("blocker_code", ""),
            "blocker_message": job.get("blocker_message", ""),
            "field_trace": job.get("last_trace", []),
            "expires_in": expires_in,
            "consequential": is_consequential_application(
                job.get("url", ""),
                inspection.get("page_title", ""),
                inspection.get("heading", ""),
                inspection.get("fields", []),
            ),
        }

    async def map_current(self, vault: VaultService, client: str, capability: str, args: dict[str, str]) -> dict[str, Any]:
        """Inspect live form and compute intelligent mappings from Personal Vault profile + documents."""
        async with self.lock:
            lease = vault.active(client, capability)
            expires_in = vault.keepalive(client, capability, lease["id"])["expires_in"]
            job = self.owned(client, args)
            inspection = await self.inspect(job)
            profile_fields = await asyncio.to_thread(
                PrivateProfile(vault).list_fields, client, capability, include_sensitive_raw=True
            )
            docs_meta = await asyncio.to_thread(PrivateDocuments(vault).catalog_detailed, client, capability)
            vault_empty = len(profile_fields) == 0 and len(docs_meta) == 0
            job["vault_empty"] = vault_empty
            mapped = map_form_fields(inspection, profile_fields, docs_meta, job.get("filled_fields"))
            mapped["url"] = inspection["url"]
            validation = validate_planned_mappings(
                inspection,
                [
                    {
                        "field_id": item["field_id"],
                        "value": item.get("proposed_value", ""),
                        "document_id": item.get("document_id", ""),
                        "vault_field_key": item.get("vault_field_key", ""),
                    }
                    for item in mapped["mappings"]
                    if item["status"] in {"auto_mapped", "needs_confirmation"}
                ],
                job.get("session_history"),
                job.get("submitted_signatures"),
            )
            job["last_mapping"] = mapped
            job["last_validation"] = validation
            trace = _build_field_trace(inspection, mapped)
            blocker_code, blocker_msg = _compute_blocker(
                inspection=inspection,
                mapping=mapped,
                vault_empty=vault_empty,
                filled_count=len(job.get("filled_fields", {})),
            )
            job["last_trace"] = trace
            job["blocker_code"] = blocker_code
            job["blocker_message"] = blocker_msg
            if not job.get("paused"):
                job["workflow_step"] = (
                    "missing_info"
                    if mapped["counts"]["missing"] or mapped["counts"]["ambiguous"]
                    else "awaiting_review"
                )
            dash = self.dashboard_status(client, args, capability=capability)
            dash["expires_in"] = expires_in
            return {
                "inspection": inspection,
                "mapping": mapped,
                "validation": validation,
                "dashboard": dash,
                "field_trace": trace,
                "vault_empty": vault_empty,
                "blocker_code": blocker_code,
                "blocker_message": blocker_msg,
                "expires_in": expires_in,
            }

    async def validate_current(self, vault: VaultService, client: str, capability: str, args: dict[str, str]) -> dict[str, Any]:
        async with self.lock:
            lease = vault.active(client, capability)
            vault.keepalive(client, capability, lease["id"])
            job = self.owned(client, args)
            inspection = await self.inspect(job)
            planned = json.loads(args.get("mappings", "[]"))
            if not isinstance(planned, list):
                raise VaultError("Invalid validation payload")
            validation = validate_planned_mappings(
                inspection, planned, job.get("session_history"), job.get("submitted_signatures")
            )
            job["last_validation"] = validation
            return validation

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

    async def _locate_field(self, page: Any, field: dict[str, Any]) -> Any:
        frame_index = field.get("frame_index", -1)
        is_custom_non_native = field.get("type") == "combobox" and field.get("tag") not in {"input", "textarea", "select"}
        if frame_index >= 0:
            target = page.frame_locator("iframe").nth(frame_index)
            if is_custom_non_native:
                if field.get("id"):
                    return target.locator(f"#{field['id']}").first
                cidx = max(0, int(field.get("custom_combo_index", 0)))
                return target.locator(
                    'button[aria-haspopup="listbox"],[role="combobox"]:not(input):not(textarea):not(select),[aria-haspopup="listbox"]:not(input):not(textarea):not(select)'
                ).nth(cidx)
            if field.get("id"):
                return target.locator(f"#{field['id']}").first
            if field.get("name"):
                return target.locator(f"[name='{field['name']}']").first
            lidx = field.get("frame_local_index", -1)
            if lidx < 0:
                lidx = field.get("dom_index", field.get("index", 0))
            return target.locator("input,textarea,select").nth(max(0, int(lidx)))
        if is_custom_non_native:
            if field.get("id"):
                return page.locator(f"#{field['id']}").first
            cidx = max(0, int(field.get("custom_combo_index", 0)))
            return page.locator(
                'button[aria-haspopup="listbox"],[role="combobox"]:not(input):not(textarea):not(select),[aria-haspopup="listbox"]:not(input):not(textarea):not(select)'
            ).nth(cidx)
        didx = field.get("dom_index", -1)
        if didx >= 0:
            return page.locator("input,textarea,select").nth(didx)
        if field.get("id"):
            return page.locator(f"#{field['id']}").first
        return page.locator("input,textarea,select").nth(max(0, int(field.get("index", 0))))

    async def read(self, page: Any, field: dict[str, Any]) -> Any:
        element = await self._locate_field(page, field)
        if field["type"] in {"checkbox", "radio"}:
            return await self.step(element.is_checked())
        if field["type"] == "file":
            return await self.step(
                element.evaluate(
                    "async e => { const out=[]; for (const f of Array.from(e.files || [])) { if(f.size>10485760) throw Error(); "
                    "const hash=await crypto.subtle.digest('SHA-256',await f.arrayBuffer()); "
                    "out.push({name:f.name,size:f.size,sha256:Array.from(new Uint8Array(hash)).map(v=>v.toString(16).padStart(2,'0')).join('')}); } return out; }"
                )
            )
        if field["type"] == "select" and field.get("multiple"):
            return await self.step(element.evaluate("e => Array.from(e.selectedOptions).map(o => o.value)"))
        if field["type"] == "combobox":
            if field.get("tag") == "input":
                val = await self.step(element.input_value())
                if val:
                    return val
                if not field.get("has_datalist"):
                    selected = await self.step(
                        element.evaluate(
                            "e => {"
                            " const box = e.closest('[data-value],[class*=\"control\"],.field,.form-group,.form-field') || e.parentElement;"
                            " const sv = box?.querySelector('[data-selected-value],[data-selected],[class*=\"singleValue\"],[class*=\"single-value\"]');"
                            " return sv && sv.textContent ? sv.textContent.trim() : '';"
                            "}"
                        )
                    )
                    return str(selected or "").strip()
                return val
            return (await self.step(element.inner_text())).strip()
        return await self.step(element.input_value())

    async def prepare(self, vault: VaultService, client: str, capability: str, args: dict[str, str]) -> dict[str, Any]:
        async with self.lock:
            lease = vault.active(client, capability)
            expires_in = vault.keepalive(client, capability, lease["id"])["expires_in"]
            job = self.owned(client, args)
            if job.get("paused"):
                raise VaultError("Workflow is paused; resume before preparing or applying actions")
            self.plans = {
                identifier: draft
                for identifier, draft in self.plans.items()
                if not draft["used"] and draft.get("lease_id") == lease["id"]
            }
            if job["identity"] != lease["identity"] or len(self.plans) >= 10:
                raise VaultError("Live plan unavailable or capacity reached; re-open the workflow")
            inspection = await self.inspect(job)
            if inspection["handoff_required"]:
                raise VaultError("Complete CAPTCHA or OTP yourself, then inspect again")
            mappings = json.loads(args.get("mappings", "[]"))
            mode = args.get("mode", "fill")
            if mode not in {"fill", "next", "submit", "back"} or not isinstance(mappings, list) or len(mappings) > 60:
                raise VaultError("Invalid live form action")
            if mode == "submit" and mappings:
                raise VaultError("Final submission requires a separate action after filling and review")
            # Lazy load profile fields only if any mapping references a vault_field_key
            profile_by_key: dict[str, dict[str, Any]] | None = None
            if any(isinstance(m, dict) and m.get("vault_field_key") for m in mappings):
                profile_list = await asyncio.to_thread(
                    PrivateProfile(vault).list_fields, client, capability, include_sensitive_raw=True
                )
                profile_by_key = {item["field_key"]: item for item in profile_list}

            selected = []
            seen = set()
            allowed_keys = {"field_id", "value", "document_id", "source_quote", "vault_field_key"}
            for mapping in mappings:
                if not isinstance(mapping, dict) or set(mapping) - allowed_keys:
                    raise VaultError("Invalid live field mapping")
                field = next((f for f in inspection["fields"] if f["field_id"] == mapping.get("field_id")), None)
                if not field or field["blocked_reason"] or field["field_id"] in seen:
                    raise VaultError("Protected, duplicate or stale field selection")
                seen.add(field["field_id"])
                value: Any = mapping.get("value", "")
                vault_field_key = str(mapping.get("vault_field_key") or "")
                sensitive_field = False
                masked_preview = ""
                if vault_field_key and value in ("", "__VAULT_REF__"):
                    assert profile_by_key is not None
                    rec = profile_by_key.get(vault_field_key)
                    if not rec or not rec.get("value"):
                        raise VaultError("Referenced Personal Vault field is unavailable")
                    value = rec["value"]
                    sensitive_field = bool(rec.get("sensitive"))
                    masked_preview = str(rec.get("masked_value") or mask_value(str(value), True))
                    if vault_field_key == "personal.dob":
                        value = format_date_for_field(str(value), field)

                if field["type"] == "select" and field.get("multiple") and isinstance(value, list):
                    if len(value) > 40 or any(not isinstance(item, str) or len(item) > 250 for item in value):
                        raise VaultError("Invalid multi-select value")
                elif not isinstance(value, (str, bool)) or len(str(value)) > 2048:
                    raise VaultError("Invalid field value")
                if isinstance(value, str) and (
                    field["type"] == "date"
                    or field.get("is_datepicker")
                    or (field["type"] == "text" and re.search(r"date|birth|\bdob\b", str(field.get("label", "")) + " " + str(field.get("name", "")), re.I))
                ):
                    value = format_date_for_field(value, field)
                if field["type"] in {"checkbox", "radio"} and not isinstance(value, bool):
                    raise VaultError("Choose an explicit checked state")
                if field["type"] == "radio" and value is not True:
                    raise VaultError("Select the desired radio choice instead of unchecking one")
                document_id = str(mapping.get("document_id", ""))
                file_hash = ""
                if field["type"] == "file":
                    document = PrivateDocuments(vault).read(client, capability, document_id)
                    file_hash = document["sha256"]
                    value = document["name"]
                elif document_id:
                    document = PrivateDocuments(vault).read(client, capability, document_id)
                    file_hash = document["sha256"]
                option_label = ""
                if field["type"] == "select":
                    if field.get("multiple") and isinstance(value, list):
                        chosen_vals = []
                        for item in value:
                            matched_val, _ = match_option(str(item), field["options"])
                            if matched_val is None:
                                raise VaultError("Select actual multi-select dropdown options")
                            chosen_vals.append(matched_val)
                        value = chosen_vals
                    else:
                        matches = [
                            o["value"]
                            for o in field["options"]
                            if not o["disabled"] and (o["value"] == value or o["label"].casefold() == str(value).casefold())
                        ]
                        if len(matches) != 1:
                            matched_val, _ = match_option(str(value), field["options"])
                            if matched_val is None:
                                raise VaultError("Select one actual dropdown option")
                            value = matched_val
                        else:
                            value = matches[0]
                elif field["type"] == "combobox" and field.get("options"):
                    matched_val, _ = match_option(str(value), field["options"])
                    if matched_val is not None:
                        opt = next((o for o in field["options"] if o["value"] == matched_val), None)
                        value = matched_val
                        if opt:
                            option_label = str(opt["label"])
                raw_digest = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
                selected.append({
                    "field": field,
                    "value": value,
                    "option_label": option_label,
                    "document_id": document_id,
                    "file_hash": file_hash,
                    "vault_field_key": vault_field_key,
                    "sensitive": sensitive_field,
                    "masked_preview": masked_preview if sensitive_field else (mask_value(str(value), True) if re.search(r"aadhaar|apaar|passport", field["label"], re.I) else value),
                    "raw_digest": raw_digest,
                })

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
            if mode == "submit":
                page_sig = f"{inspection['url']}::{inspection['schema_hash']}"
                fields_sig = hashlib.sha256(
                    json.dumps(
                        [{"name": f.get("name"), "label": f.get("label"), "type": f.get("type")} for f in inspection["fields"]],
                        sort_keys=True,
                    ).encode()
                ).hexdigest()
                schema_sig = f"{job['origin']}::{fields_sig}"
                action_sig = f"{job['origin']}::{action['label'] if action else ''}::{json.dumps(action.get('form') if action else None, sort_keys=True)}"
                submitted = job.get("submitted_signatures", set())
                if inspection.get("already_submitted_notice") or page_sig in submitted or schema_sig in submitted or action_sig in submitted:
                    raise VaultError("Duplicate submission blocked; this page already appears submitted")
                if (
                    is_consequential_application(
                        inspection["url"],
                        inspection.get("page_title", ""),
                        inspection.get("heading", ""),
                        inspection["fields"],
                    )
                    and args.get("guardian_confirmed") != "true"
                ):
                    raise VaultError("Consequential application submission requires explicit parent/guardian review confirmation")
            if mode == "fill" and not selected:
                raise VaultError("Select fields or documents to fill")

            identifier = uuid.uuid4().hex
            submission_values = []
            if mode in {"next", "submit"}:
                if (mode == "submit" or (action and action["tag"] != "a")) and any(
                    f["blocked_reason"].startswith("Protected") for f in inspection["fields"]
                ):
                    raise VaultError("Protected fields require the user to submit manually")
                for field in inspection["fields"]:
                    if not field["blocked_reason"]:
                        element = await self._locate_field(job["page"], field)
                        if mode == "submit" and not await element.evaluate("e=>!e.validity || e.validity.valid"):
                            raise VaultError("Resolve every browser validation error before submission")
                        val_read = await self.read(job["page"], field)
                        if field["type"] == "file" and val_read and val_read != [job["uploads"].get(field["field_id"])]:
                            raise VaultError("Select file bytes through the private vault before submitting")
                        submission_values.append({"field": field, "value": val_read})

            payload = {
                "session_id": job["id"],
                "schema_hash": inspection["schema_hash"],
                "url": inspection["url"],
                "mode": mode,
                "selected": selected,
                "action": action,
                "lease_id": lease["id"],
                "submission_values": submission_values,
            }
            envelope = self.checked_seal(vault, client, capability, identifier, payload)
            plan_hash = hashlib.sha256(envelope["nonce"] + envelope["cipher"]).hexdigest()
            self.plans[identifier] = {
                **envelope,
                "plan_hash": plan_hash,
                "client": client,
                "lease_id": lease["id"],
                "used": False,
            }
            return {"plan_id": identifier, "plan_hash": plan_hash, "lease_id": lease["id"], "expires_in": expires_in}

    @staticmethod
    def _is_benign_conditional_expansion(
        current: dict[str, Any], fresh: dict[str, Any], prior_fields: list[dict[str, Any]]
    ) -> bool:
        """Allow safe conditional field/option expansion after prior inputs without allowing action or field tampering."""
        if not prior_fields:
            return False
        fresh_by_id = {f["field_id"]: f for f in fresh["fields"]}
        prior_ok = all(
            f["field_id"] in fresh_by_id
            and fresh_by_id[f["field_id"]]["type"] == f["type"]
            and fresh_by_id[f["field_id"]]["name"] == f["name"]
            for f in prior_fields
        )
        if not prior_ok:
            return False
        cur_actions = [(a.get("label"), a.get("href")) for a in current.get("actions", [])]
        fresh_actions = [(a.get("label"), a.get("href")) for a in fresh.get("actions", [])]
        if cur_actions != fresh_actions:
            return False
        cur_active = sum(1 for f in current["fields"] if not f.get("blocked_reason"))
        fresh_active = sum(1 for f in fresh["fields"] if not f.get("blocked_reason"))
        if len(fresh["fields"]) > len(current["fields"]) or fresh_active > cur_active:
            return True
        cur_opts = [(f["field_id"], tuple(o.get("value") for o in f.get("options", []))) for f in current["fields"]]
        fresh_opts = [(f["field_id"], tuple(o.get("value") for o in f.get("options", []))) for f in fresh["fields"]]
        return cur_opts != fresh_opts

    @staticmethod
    def _combobox_matches(actual: Any, expected: Any, option_label: str = "") -> bool:
        act = str(actual or "").strip().casefold()
        if not act:
            return False
        targets = {str(expected or "").strip().casefold()}
        if option_label:
            targets.add(str(option_label).strip().casefold())
        targets.discard("")
        if act in targets:
            return True
        lines = {part.strip().casefold() for part in str(actual).splitlines() if part.strip()}
        return bool(lines & targets)

    async def _write_control(
        self,
        page: Any,
        field: dict[str, Any],
        value: Any,
        vault: VaultService,
        client: str,
        capability: str,
        document_id: str,
        file_hash: str,
        option_label: str = "",
        job: dict[str, Any] | None = None,
    ) -> tuple[bool, Any, str]:
        element = await self._locate_field(page, field)
        if field["type"] == "file":
            doc = PrivateDocuments(vault).read(client, capability, document_id)
            if doc["sha256"] != file_hash:
                raise VaultError("Selected upload document changed")
            await self.step(
                element.set_input_files(
                    {"name": doc["name"], "mimeType": mimetypes.guess_type(doc["name"])[0] or "application/octet-stream", "buffer": doc["data"]}
                )
            )
            await asyncio.sleep(0.05)
            actual = await self.read(page, field)
            expected_file = {"name": doc["name"], "size": len(doc["data"]), "sha256": doc["sha256"]}
            return actual == [expected_file], expected_file, "set_input_files"
        if field["type"] in {"checkbox", "radio"}:
            try:
                await self.step(element.set_checked(bool(value), force=bool(field.get("visually_hidden_interactive"))))
            except Exception:
                if field.get("id"):
                    await self.step(page.locator(f"label[for='{field['id']}']").first.click())
                else:
                    raise
            actual = await self.read(page, field)
            if actual != bool(value) and field.get("visually_hidden_interactive") and field.get("id"):
                await self.step(page.locator(f"label[for='{field['id']}']").first.click())
                actual = await self.read(page, field)
            return actual == bool(value), None, "set_checked"
        if field["type"] == "select":
            if field.get("triggers_postback") and job is not None:
                job["allow_postback"] = True
            try:
                if field.get("multiple") and isinstance(value, list):
                    await self.step(element.select_option(value=value))
                    actual = await self.read(page, field)
                    return sorted(actual) == sorted(value), None, "select_multiple"
                await self.step(element.select_option(value=value))
                if field.get("triggers_postback"):
                    with suppress(Exception):
                        await self.step(page.wait_for_load_state("domcontentloaded", timeout=5000), 6)
                    await asyncio.sleep(0.15)
                else:
                    await asyncio.sleep(0.05)
                return await self.read(page, field) == value, None, "select_option"
            finally:
                if job is not None:
                    job["allow_postback"] = False
        if field["type"] == "combobox":
            if field.get("tag") == "input" and field.get("has_datalist"):
                await self.step(element.fill(str(value)))
                await self.step(element.press("Tab"))
                return await self.read(page, field) == str(value), None, "fill_datalist"
            try:
                await self.step(element.click(timeout=2000), 4)
            except Exception:
                await self.step(element.click(force=True, timeout=2000), 4)
            await asyncio.sleep(0.06)
            target_label = option_label or str(value)
            target_val = str(value)
            frame_idx = field.get("frame_index", -1)
            pick_script = """([targetLbl, targetVal]) => {
              const clean = s => String(s || '').replace(/\\s+/g, ' ').trim();
              const vis = el => !!(el && el.getClientRects && el.getClientRects().length > 0);
              const nodes = Array.from(document.querySelectorAll('[role="option"], [role="listbox"] [data-value], ul[role="listbox"] > li')).filter(vis);
              const tl = targetLbl.toLowerCase();
              const tv = targetVal.toLowerCase();
              let idx = nodes.findIndex(o => clean(o.textContent).toLowerCase() === tl || clean(o.getAttribute('data-value') || '').toLowerCase() === tv);
              if (idx < 0) {
                const esc = tl.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\\\$&');
                const rx = new RegExp('\\\\b' + esc + '\\\\b', 'i');
                idx = nodes.findIndex(o => rx.test(clean(o.textContent)));
              }
              return idx;
            }"""
            target_eval = page.frames[frame_idx + 1] if frame_idx >= 0 and frame_idx + 1 < len(page.frames) else page
            best_idx = await self.step(target_eval.evaluate(pick_script, [target_label, target_val]), 3)
            if (best_idx is None or best_idx < 0) and field.get("tag") == "input":
                await self.step(element.press_sequentially(target_label, delay=15), 4)
                await asyncio.sleep(0.06)
                best_idx = await self.step(target_eval.evaluate(pick_script, [target_label, target_val]), 3)
            if isinstance(best_idx, int) and best_idx >= 0:
                if frame_idx >= 0:
                    opt_loc = page.frame_locator("iframe").nth(frame_idx).locator(
                        '[role="option"], [role="listbox"] [data-value], ul[role="listbox"] > li'
                    ).filter(has_text=re.compile(r".+")).nth(best_idx)
                    # Click via DOM index matching visible options safely
                    await self.step(
                        target_eval.evaluate(
                            "i => { const vis=el=>!!(el&&el.getClientRects&&el.getClientRects().length>0); const n=Array.from(document.querySelectorAll('[role=\"option\"],[role=\"listbox\"] [data-value],ul[role=\"listbox\"] > li')).filter(vis)[i]; if(n){ n.scrollIntoView({block:'nearest'}); n.click(); } }",
                            best_idx,
                        ),
                        3,
                    )
                else:
                    await self.step(
                        page.evaluate(
                            "i => { const vis=el=>!!(el&&el.getClientRects&&el.getClientRects().length>0); const n=Array.from(document.querySelectorAll('[role=\"option\"],[role=\"listbox\"] [data-value],ul[role=\"listbox\"] > li')).filter(vis)[i]; if(n){ n.scrollIntoView({block:'nearest'}); n.click(); } }",
                            best_idx,
                        ),
                        3,
                    )
            else:
                # Option not found via exact/boundary match
                with suppress(Exception):
                    await self.step(page.keyboard.press("Escape"), 2)
                return False, None, "select_combobox_option"
            await asyncio.sleep(0.06)
            actual_text = await self.read(page, field)
            return self._combobox_matches(actual_text, value, option_label), None, "select_combobox_option"

        val_str = str(value)
        if field["type"] == "date" and re.fullmatch(r"\d{2}[-/]\d{2}[-/]\d{4}", val_str):
            val_str = format_date_for_field(val_str, field)

        if field.get("readonly") and field.get("is_datepicker"):
            await self.step(
                element.evaluate(
                    "(e, val) => { const desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value'); if (desc && desc.set) desc.set.call(e, val); else e.value = val; e.dispatchEvent(new Event('input', {bubbles:true})); e.dispatchEvent(new Event('change', {bubbles:true})); }",
                    val_str,
                )
            )
            return await self.read(page, field) == val_str, None, "datepicker_set_value"

        date_text = (
            field["type"] == "text"
            and re.search(r"date|birth|\bdob\b", field["label"] + " " + field["name"], re.I)
            and re.fullmatch(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}", val_str)
        )
        if date_text:
            await self.step(element.fill(""))
            await self.step(element.press_sequentially(val_str, delay=15))
            await self.step(element.press("Tab"))
            return await self.read(page, field) == val_str, None, "type_date_text"

        await self.step(element.fill(val_str))
        if await self.read(page, field) != val_str:
            await self.step(element.fill(""))
            await self.step(element.press_sequentially(val_str, delay=10))
            await self.step(element.press("Tab"))
        if await self.read(page, field) != val_str:
            await self.step(
                element.evaluate(
                    "(e, val) => { const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype; const desc = Object.getOwnPropertyDescriptor(proto, 'value'); if (desc && desc.set) desc.set.call(e, val); else e.value = val; if (e._valueTracker) e._valueTracker.setValue(''); e.dispatchEvent(new Event('input', {bubbles:true})); e.dispatchEvent(new Event('change', {bubbles:true})); }",
                    val_str,
                )
            )
        return await self.read(page, field) == val_str, None, "fill_input"

    async def plan(self, vault: VaultService, client: str, capability: str, args: dict[str, str], operation: str | None = None) -> dict[str, Any]:
        async with self.lock:
            lease = vault.active(client, capability)
            expires_in = vault.keepalive(client, capability, lease["id"])["expires_in"]
            job = self.owned(client, args)
            if job.get("paused"):
                raise VaultError("Workflow is paused; resume before executing form actions")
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
                return {
                    "description": "Authorize this exact data batch and action on the real website. Fields, file bytes and page transitions may transmit to this origin. Submission is a separate explicitly selected action.",
                    "origin": job["origin"],
                    "mode": plan["mode"],
                    "count": len(plan["selected"]),
                    "expires_in": expires_in,
                    "private_preview": [
                        {
                            "field_id": m["field"]["field_id"],
                            "label": m["field"]["label"],
                            "value": m.get("masked_preview", m["value"]) if m.get("sensitive") else m["value"],
                            "document_id": m.get("document_id", ""),
                            "file_hash": m.get("file_hash", ""),
                            "declaration": m["field"]["declaration"],
                        }
                        for m in [
                            *plan["selected"],
                            *[
                                old
                                for old in plan["submission_values"]
                                if old["field"]["field_id"] not in {new["field"]["field_id"] for new in plan["selected"]}
                            ],
                        ]
                    ],
                    "action_label": plan["action"]["label"] if plan["action"] else plan["mode"],
                }

            page = job["page"]
            before = [{"field_id": m["field"]["field_id"], "value": await self.read(page, m["field"])} for m in plan["selected"]]
            for selected in plan["submission_values"]:
                if await self.read(page, selected["field"]) != selected["value"]:
                    raise VaultError("Submission data changed; review the exact current contents again")
            claim = self.checked_seal(
                vault,
                client,
                capability,
                operation,
                {"plan": plan, "before": before, "state": "claimed_before_browser_action"},
            )
            with vault.store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS private_form_operations(id TEXT PRIMARY KEY, plan_id TEXT UNIQUE, nonce BLOB, cipher BLOB, result_nonce BLOB, result_cipher BLOB)"
                )
                if connection.execute("SELECT COUNT(*) FROM private_form_operations").fetchone()[0] >= 500:
                    raise VaultError("Private form operation capacity reached")
                connection.execute(
                    "INSERT INTO private_form_operations(id,plan_id,nonce,cipher) VALUES(?,?,?,?)",
                    (operation, args["plan_id"], claim["nonce"], claim["cipher"]),
                )
                vault.active(client, capability)
            draft["used"] = True
            job["verified"] = None
            blocked_before = job["blocked"]
            results: list[dict[str, Any]] = []
            actions_tried: dict[str, str] = {}
            conditional_detected = False
            fresh_after_conditional: dict[str, Any] | None = None

            try:
                job["allow_post"] = any(m["field"]["type"] == "file" for m in plan["selected"])
                for idx, mapping in enumerate(plan["selected"]):
                    vault.active(client, capability)
                    vault.keepalive(client, capability, lease["id"])
                    fresh = await self.inspect(job)
                    if fresh["schema_hash"] != plan["schema_hash"]:
                        prior_fields = [item["field"] for item in plan["selected"][:idx]]
                        if idx > 0 and plan["mode"] == "fill" and self._is_benign_conditional_expansion(current, fresh, prior_fields):
                            conditional_detected = True
                            fresh_after_conditional = fresh
                            break
                        raise VaultError("Form changed during the batch; completed actions will not be repeated")

                    field = mapping["field"]
                    verified, expected_file, action_tried = await self._write_control(
                        page,
                        field,
                        mapping["value"],
                        vault,
                        client,
                        capability,
                        mapping["document_id"],
                        mapping["file_hash"],
                        option_label=mapping.get("option_label", ""),
                        job=job,
                    )
                    actions_tried[field["field_id"]] = action_tried
                    if verified and expected_file is not None:
                        job["uploads"][field["field_id"]] = expected_file
                    element = await self._locate_field(page, field)
                    validation = await self.step(
                        element.evaluate(
                            "e => ({valid:!e.validity || e.validity.valid,message:e.validationMessage || '',ariaInvalid:e.getAttribute('aria-invalid')==='true'})"
                        )
                    )
                    results.append({"field_id": field["field_id"], "verified": verified, "action_tried": action_tried, **validation})
                    if not verified:
                        raise VaultError("A field failed independent read-back; inspect before continuing")
                    # Record verified write in session ledger for progress and cross-page checks
                    job.setdefault("filled_fields", {})[field["field_id"]] = {
                        "label": field["label"],
                        "masked_value": mapping.get("masked_preview", ""),
                        "source": "Vault profile" if mapping.get("vault_field_key") else "Reviewed entry",
                    }
                    if mapping.get("vault_field_key"):
                        job.setdefault("session_history", {})[mapping["vault_field_key"]] = {
                            "raw_digest": mapping.get("raw_digest", ""),
                            "masked_value": mapping.get("masked_preview", ""),
                        }

                if not conditional_detected and plan["mode"] == "fill":
                    post_batch = await self.inspect(job)
                    if post_batch["schema_hash"] != plan["schema_hash"]:
                        prior_fields = [item["field"] for item in plan["selected"]]
                        if self._is_benign_conditional_expansion(current, post_batch, prior_fields):
                            conditional_detected = True
                            fresh_after_conditional = post_batch

                if conditional_detected and fresh_after_conditional is not None:
                    job["status"] = "conditional_fields_detected"
                    job["workflow_step"] = "conditional_fields"
                    trace = _build_field_trace(fresh_after_conditional, job.get("last_mapping"), results, actions_tried)
                    job["last_trace"] = trace
                    result = {
                        "status": job["status"],
                        "fields": results,
                        "new_fields": fresh_after_conditional["fields"],
                        "field_trace": trace,
                        "expires_in": vault.keepalive(client, capability, lease["id"])["expires_in"],
                        "blocked_requests": job["blocked"] - blocked_before,
                        "message": "New conditional or cascading fields appeared after an input. Review and map those fields before continuing; completed actions will not be repeated.",
                    }
                else:
                    for mapping in plan["selected"]:
                        expected = (
                            [job["uploads"].get(mapping["field"]["field_id"])]
                            if mapping["field"]["type"] == "file"
                            else mapping["value"]
                        )
                        actual_final = await self.read(page, mapping["field"])
                        if mapping["field"]["type"] == "select" and mapping["field"].get("multiple") and isinstance(expected, list):
                            matched_final = sorted(actual_final) == sorted(expected)
                        elif mapping["field"]["type"] == "combobox":
                            matched_final = self._combobox_matches(actual_final, expected, mapping.get("option_label", ""))
                        else:
                            matched_final = actual_final == expected
                        if not matched_final:
                            for checked in results:
                                if checked["field_id"] == mapping["field"]["field_id"]:
                                    checked["verified"] = False
                                    checked["message"] = "The website changed this value after input. Review its actual format before another batch."
                            raise VaultError("Final field read-back changed")

                    for field in current["fields"]:
                        if not field["blocked_reason"]:
                            element = await self._locate_field(page, field)
                            validation = await self.step(
                                element.evaluate(
                                    "e=>({valid:!e.validity||e.validity.valid,message:e.validationMessage||'',ariaInvalid:e.getAttribute('aria-invalid')==='true'})"
                                )
                            )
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
                            mapped = next(
                                (m for m in plan["selected"] if m["field"]["field_id"] == previous["field"]["field_id"]),
                                None,
                            )
                            expected = (
                                previous["value"]
                                if mapped is None
                                else [job["uploads"].get(mapped["field"]["field_id"])]
                                if mapped["field"]["type"] == "file"
                                else mapped["value"]
                            )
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
                            with suppress(Exception):
                                await self.step(page.wait_for_load_state("domcontentloaded"))
                        changed = False
                        for _ in range(50):
                            fresh = await self.inspect(job)
                            if fresh["url"] != plan["url"] or fresh["schema_hash"] != plan["schema_hash"]:
                                changed = True
                                break
                            await asyncio.sleep(0.1)
                        if changed and plan["mode"] in {"next", "back"}:
                            await self._inspect_with_settle(job, max_wait=0.8)
                        if plan["mode"] == "submit":
                            sigs = job.setdefault("submitted_signatures", set())
                            sigs.add(f"{plan['url']}::{plan['schema_hash']}")
                            fields_sig = hashlib.sha256(
                                json.dumps(
                                    [{"name": f.get("name"), "label": f.get("label"), "type": f.get("type")} for f in current["fields"]],
                                    sort_keys=True,
                                ).encode()
                            ).hexdigest()
                            sigs.add(f"{job['origin']}::{fields_sig}")
                            act = plan.get("action")
                            sigs.add(f"{job['origin']}::{act['label'] if act else ''}::{json.dumps(act.get('form') if act else None, sort_keys=True)}")
                            job["status"] = "submission_action_executed_review_site_result"
                            job["workflow_step"] = "submitted_review"
                        elif changed:
                            job["filled_fields"] = {}
                            job["last_mapping"] = None
                            job["last_trace"] = _build_field_trace(job.get("last_inspection") or current)
                            job["status"] = "page_changed"
                            job["workflow_step"] = "page_changed"
                        else:
                            job["status"] = "no_page_transition_detected"
                    else:
                        job["status"] = "filled_verify_application_state" if valid else "needs_correction"
                        job["workflow_step"] = "ready_to_submit" if valid else "needs_correction"

                    if plan["mode"] == "fill":
                        trace = _build_field_trace(current, job.get("last_mapping"), results, actions_tried)
                        job["last_trace"] = trace
                        blocker_code, blocker_msg = _compute_blocker(
                            inspection=current,
                            mapping=job.get("last_mapping"),
                            vault_empty=bool(job.get("vault_empty")),
                            filled_count=len(job.get("filled_fields", {})),
                        )
                        job["blocker_code"] = blocker_code
                        job["blocker_message"] = blocker_msg

                    job["verified"] = self.checked_seal(vault, client, capability, job["id"], {"plan": plan, "results": results})
                    result = {
                        "status": job["status"],
                        "fields": results,
                        "field_trace": job["last_trace"],
                        "expires_in": vault.keepalive(client, capability, lease["id"])["expires_in"],
                        "blocked_requests": job["blocked"] - blocked_before,
                        "message": (
                            "Actual DOM values checked. Review the real browser. No final submission occurred."
                            if plan["mode"] != "submit"
                            else "The exact approved submission control was activated; confirm acceptance on the website. No success receipt is inferred."
                        ),
                    }
            except Exception as exc:
                job["status"] = (
                    "needs_correction"
                    if any(not r["valid"] or r["ariaInvalid"] for r in results)
                    else "interrupted_no_automatic_retry"
                )
                job["workflow_step"] = job["status"]
                trace = _build_field_trace(current, job.get("last_mapping"), results, actions_tried)
                job["last_trace"] = trace
                result = {
                    "status": job["status"],
                    "fields": results,
                    "field_trace": trace,
                    "expires_in": vault.keepalive(client, capability, lease["id"])["expires_in"],
                    "message": f"Action interrupted or unsupported ({exc}). Inspect the actual browser and correct/reinspect before a new explicit batch. Completed actions will not be replayed.",
                }
            finally:
                job["allow_navigation"] = False
                job["allow_post"] = False
                job["allow_postback"] = False

            final = self.checked_seal(vault, client, capability, operation, result)
            with vault.store.connect() as connection:
                connection.execute(
                    "UPDATE private_form_operations SET result_nonce=?,result_cipher=? WHERE id=?",
                    (final["nonce"], final["cipher"], operation),
                )
            self.check()
            return result


live_forms = LiveForms()
