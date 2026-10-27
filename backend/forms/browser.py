"""Read metadata from one already open isolated browser form; never read input values."""

import asyncio
import hashlib
import json
import re
from typing import Any
from urllib.parse import urlsplit

from backend.computer_use.browser import browser_controller
from backend.forms.schema import normalize_fields
from backend.security.kill_switch import kill_switch

# Fixed inspection code only. The form index is an argument, never executable text.
INSPECT_SCRIPT = r"""index => {
  if (document.querySelector('input[type=password], input[autocomplete="one-time-code"], .g-recaptcha, .h-captcha, [data-sitekey]'))
    return {error:'Protected authentication or CAPTCHA form: manual handling required'};
  if (Array.from(document.querySelectorAll('input')).some(e => ['disc','circle','square'].includes(getComputedStyle(e).getPropertyValue('-webkit-text-security'))))
    return {error:'Protected masked field: manual handling required'};
  const form = document.forms[index];
  if (!form) return {error:'Selected form is unavailable; custom forms are not supported'};
  if (form.querySelector('iframe,[contenteditable=true]')) return {error:'Embedded or custom forms require manual inspection'};
  if (Array.from(form.querySelectorAll('*')).some(e => e.shadowRoot || e.tagName.includes('-')))
    return {error:'Custom shadow controls require manual inspection'};
  const controls = Array.from(form.elements).filter(e => ['INPUT','TEXTAREA','SELECT'].includes(e.tagName));
  if (controls.length > 30) return {error:'Form exceeds the 30-control limit'};
  const fields = controls.map(e => {
    const labels = Array.from(e.labels || []).map(label => {
      const copy = label.cloneNode(true);
      copy.querySelectorAll('input,select,textarea,script,style').forEach(node => node.remove());
      return copy.textContent.trim();
    }).join(' ');
    const visible = e.getClientRects().length > 0;
    return {type:e.tagName === 'INPUT' ? e.type : e.tagName.toLowerCase(), label:labels || e.getAttribute('aria-label') || '',
      id:e.id,name:e.name,autocomplete:e.autocomplete || '',required:e.required,disabled:e.disabled || !visible,
      readonly:e.readOnly,pattern:e.hasAttribute('pattern'),multiple:e.multiple,
      maxlength:e.getAttribute('maxlength'),min:e.getAttribute('min'),max:e.getAttribute('max'),
      options:e.tagName === 'SELECT' ? Array.from(e.options).slice(0,41).map(o => ({value:o.value,label:o.textContent,disabled:o.disabled})) : []};
  });
  return {fields};
}"""


def schema_hash(fields: list[dict[str, Any]], target: str) -> str:
    return hashlib.sha256(json.dumps({"fields": fields, "target": target}, sort_keys=True).encode()).hexdigest()


async def inspect_browser(form_index: int) -> dict[str, Any]:
    if kill_switch.is_halted:
        raise ValueError("Emergency stop is active")
    page = browser_controller._page
    if page is None or page.is_closed():
        raise ValueError("JARVIS browser page unavailable; paste form markup or open a page through the existing browser tool")
    url = page.url
    parsed = urlsplit(url)
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Credential-bearing browser URL requires manual handling")
    if parsed.scheme not in {"http", "https"} or not browser_controller.is_domain_allowlisted(url):
        raise ValueError("Browser page is outside the existing domain allowlist")
    if re.search(r"1password|bitwarden|lastpass|keepersecurity|dashlane|password|/login|/auth|/reset", url, re.IGNORECASE):
        raise ValueError("Protected browser page: manual handling required")
    try:
        result = await asyncio.wait_for(page.evaluate(INSPECT_SCRIPT, form_index), timeout=5)
    except Exception:
        raise ValueError("Browser inspection unavailable; keep control with the user") from None
    if page.url != url or kill_switch.is_halted:
        raise ValueError("Browser page changed or emergency stop is active")
    if result.get("error"):
        raise ValueError(result["error"])
    fields = normalize_fields(result["fields"])
    return {"fields": fields, "schema_hash": schema_hash(fields, url + "#form=" + str(form_index)),
            "source_label": "Browser form at " + parsed.scheme + "://" + str(parsed.hostname) + (":" + str(parsed.port) if parsed.port else ""),
            "page": page}
