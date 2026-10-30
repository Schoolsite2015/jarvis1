"""Fixed metadata inspection for real forms. No model-generated selectors/scripts."""

import re
from typing import Any
from urllib.parse import urlsplit

from backend.forms.schema import CONSENT, PROTECTED
from backend.vault.crypto import VaultError
from backend.vault.store import fingerprint

INSPECT = r"""() => {
 const clean = s => String(s || '').trim().slice(0,200);
 const controls = Array.from(document.querySelectorAll('input,textarea,select'));
 if (controls.length > 150) return {error:true};
 const fields = controls.map((e,index) => {
   const labels = Array.from(e.labels || []).map(l => { const c=l.cloneNode(true); c.querySelectorAll('input,textarea,select,script,style').forEach(n=>n.remove()); return c.textContent; }).join(' ');
   return {index,tag:e.tagName.toLowerCase(),type:e.tagName==='INPUT'?e.type:e.tagName.toLowerCase(),label:clean(labels || e.getAttribute('aria-label') || e.placeholder || e.name || e.id),name:clean(e.name),id:clean(e.id),required:e.required,disabled:e.disabled || !e.getClientRects().length,readonly:!!e.readOnly,masked:['disc','circle','square'].includes(getComputedStyle(e).getPropertyValue('-webkit-text-security')),max:e.max || '',min:e.min || '',maxlength:e.maxLength,accept:e.accept || '',multiple:!!e.multiple,options:e.tagName==='SELECT'?Array.from(e.options).slice(0,150).map(o=>({value:o.value,label:clean(o.textContent),disabled:o.disabled})):[]};
 });
 const actions=Array.from(document.querySelectorAll('button,input[type=submit],a[href]')).filter(e=>e.getClientRects().length && !e.disabled).slice(0,80).map((e,index)=>({index,tag:e.tagName.toLowerCase(),type:e.type || '',label:clean(e.innerText || e.value || e.getAttribute('aria-label')),href:e.tagName==='A'?e.href:'',form:e.form?{action:e.form.action,method:e.form.method}:null}));
 const challenge=!!document.querySelector('iframe[src*=recaptcha],iframe[src*=hcaptcha],iframe[src*=turnstile],.g-recaptcha,.h-captcha,input[autocomplete=one-time-code]');
 return {fields,actions,challenge};
}"""


def target_url(value: str) -> tuple[str, str]:
    try:
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.port not in (None, 443) or len(value) > 500 or not re.fullmatch(r"[a-zA-Z0-9.-]+", parsed.hostname)
                or re.search(r"(?:^|/)(?:login|signin|auth|checkout|payment|reset)(?:/|$)", parsed.path, re.I)
                or any(word in parsed.hostname.lower() for word in ("1password", "bitwarden", "lastpass", "dashlane", "keepersecurity"))):
            raise ValueError
        import ipaddress

        try:
            ipaddress.ip_address(parsed.hostname)
        except ValueError:
            pass
        else:
            raise ValueError
        return value, "https://" + parsed.hostname.lower()
    except ValueError as exc:
        raise VaultError("Choose a public HTTPS form URL without credentials, query or fragment") from exc


def normalize(raw: dict[str, Any], url: str) -> dict[str, Any]:
    if raw.get("error"):
        raise VaultError("Live form exceeds the control limit")
    fields = []
    for field in raw["fields"]:
        identity = " ".join(str(field.get(k, "")) for k in ("label", "name", "id"))
        kind = field["type"]
        reason = ""
        if field["masked"] or kind == "password" or PROTECTED.search(identity):
            reason = "Protected control: user completes passwords, OTP, CAPTCHA and payments"
        elif kind in {"hidden", "submit", "button", "reset", "image"} or field["disabled"] or field["readonly"]:
            reason = "Hidden, disabled, read-only or action control"
        elif kind not in {"text", "textarea", "email", "tel", "url", "number", "date", "datetime-local", "month", "time", "select", "checkbox", "radio", "file", "color", "range"}:
            reason = "Custom control requires user handling"
        fields.append({**field, "field_id": "f" + str(field["index"]), "blocked_reason": reason, "declaration": bool(CONSENT.search(identity))})
    actions = [{**action, "action_id": "a" + str(action["index"])} for action in raw["actions"]]
    metadata = {"url": url, "fields": fields, "actions": actions, "handoff_required": raw["challenge"]}
    return {**metadata, "schema_hash": fingerprint(metadata)}
