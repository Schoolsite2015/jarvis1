"""Fixed metadata inspection for real forms. No model-generated selectors/scripts."""

import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

from backend.forms.schema import CONSENT, PROTECTED
from backend.storage.memories import detect_sensitive_data
from backend.vault.crypto import VaultError
from backend.vault.store import fingerprint

INSPECT = r"""() => {
 const clean = s => String(s || '').replace(/\s+/g, ' ').trim().slice(0, 200);
 const isVisible = el => !!(el && el.getClientRects && el.getClientRects().length > 0);
 const inspectDoc = (doc, win, frameIndex) => {
   const controls = [];
   const seen = new Set();
   const walk = (root, inShadow) => {
     const nodes = root.querySelectorAll('input,textarea,select,[role="combobox"],button[aria-haspopup="listbox"],[aria-haspopup="listbox"]');
     for (const e of nodes) {
       if (seen.has(e)) continue;
       seen.add(e);
       controls.push({ e, inShadow });
     }
     if (root.querySelectorAll) {
       for (const host of root.querySelectorAll('*')) {
         if (host.shadowRoot) walk(host.shadowRoot, true);
       }
     }
   };
   walk(doc, false);
   return { controls, doc, win, frameIndex };
 };

 const docs = [inspectDoc(document, window, -1)];
 const crossOriginIframes = [];
 const iframes = Array.from(document.querySelectorAll('iframe'));
 iframes.forEach((iframe, fIdx) => {
   try {
     if (iframe.contentDocument && iframe.contentWindow) {
       docs.push(inspectDoc(iframe.contentDocument, iframe.contentWindow, fIdx));
       return;
     }
   } catch (_) {}
   let srcOrigin = '';
   try {
     if (iframe.src && /^https?:/i.test(iframe.src)) {
       srcOrigin = new URL(iframe.src).origin;
     }
   } catch (_) {}
   if (srcOrigin && srcOrigin !== window.location.origin) {
     crossOriginIframes.push({
       frame_index: fIdx,
       src_origin: srcOrigin,
       title: clean(iframe.title || iframe.getAttribute('aria-label') || ''),
       visible: isVisible(iframe),
     });
   }
 });

 const allControls = [];
 for (const entry of docs) {
   for (const item of entry.controls) {
     allControls.push({ ...item, doc: entry.doc, win: entry.win, frameIndex: entry.frameIndex });
   }
 }
 if (allControls.length > 300) return { error: true };

 const getNearestHeading = (el) => {
   const fieldset = el.closest('fieldset');
   if (fieldset) {
     const legend = fieldset.querySelector('legend');
     if (legend && clean(legend.textContent)) return clean(legend.textContent);
   }
   let cur = el;
   for (let step = 0; step < 6 && cur; step++) {
     let prev = cur.previousElementSibling;
     while (prev) {
       if (/^H[1-4]$/.test(prev.tagName) || prev.getAttribute('role') === 'heading') {
         const txt = clean(prev.textContent);
         if (txt) return txt;
       }
       const innerH = prev.querySelector('h1,h2,h3,h4,[role="heading"]');
       if (innerH && clean(innerH.textContent)) return clean(innerH.textContent);
       prev = prev.previousElementSibling;
     }
     cur = cur.parentElement;
   }
   return '';
 };

 const labelTextOf = node => {
   if (!node) return '';
   const copy = node.cloneNode(true);
   copy.querySelectorAll('input,textarea,select,script,style,[role="listbox"],[role="option"]').forEach(n => n.remove());
   return clean(copy.textContent);
 };

 const getLabelText = (e, doc, tag, type) => {
   const labels = Array.from(e.labels || []).map(l => labelTextOf(l)).filter(Boolean).join(' ');
   if (labels) return clean(labels);
   if (clean(e.getAttribute('aria-label'))) return clean(e.getAttribute('aria-label'));
   const labelledBy = e.getAttribute('aria-labelledby');
   if (labelledBy) {
     const refText = labelledBy.split(/\s+/).map(id => labelTextOf(doc.getElementById(id))).filter(Boolean).join(' ');
     if (refText) return clean(refText);
   }
   const cell = e.closest('td');
   if (cell && cell.previousElementSibling && clean(cell.previousElementSibling.textContent)) {
     return clean(cell.previousElementSibling.textContent);
   }
   const prev = e.previousElementSibling;
   if (prev && ['LABEL', 'SPAN', 'P', 'DIV', 'STRONG'].includes(prev.tagName) && !prev.querySelector('input,textarea,select,[role="combobox"]')) {
     const pt = labelTextOf(prev);
     if (pt) return pt;
   }
   // Wrapper field / React-Select container <label>
   const wrapper = e.closest('.field,.form-group,.form-field,.upload-group,[data-field]') || e.parentElement;
   if (wrapper) {
     const wrapLabel = wrapper.querySelector('label,.field-label');
     if (wrapLabel && !wrapLabel.querySelector('input,textarea,select')) {
       const wt = labelTextOf(wrapLabel);
       if (wt) return wt;
     }
     if (type === 'file') {
       const uploadBtn = wrapper.querySelector('button,[role="button"]') || wrapper.parentElement?.querySelector('button,[role="button"]');
       if (uploadBtn && clean(uploadBtn.textContent)) return clean(uploadBtn.textContent);
     }
   }
   if (tag === 'button' || e.getAttribute('role') === 'combobox') {
     const btnTxt = clean(e.getAttribute('data-placeholder') || e.textContent);
     if (btnTxt && !/^choose|^select\b/i.test(btnTxt)) return btnTxt;
   }
   return clean(e.getAttribute('placeholder') || e.name || e.id);
 };

 const getHintText = (e, doc) => {
   const desc = e.getAttribute('aria-describedby');
   if (desc) {
     const t = desc.split(/\s+/).map(id => doc.getElementById(id)?.textContent || '').join(' ');
     if (clean(t)) return clean(t);
   }
   return '';
 };

 let topIndex = 0;
 const frameLocalNativeCounts = {};
 const frameLocalComboCounts = {};
 const fields = [];
 const radioGroups = new Map();

 allControls.forEach((item, globalIdx) => {
   const { e, doc, win, frameIndex, inShadow } = item;
   const tag = e.tagName.toLowerCase();
   const isAriaInputCombo = tag === 'input' && (e.getAttribute('role') === 'combobox' || e.getAttribute('aria-haspopup') === 'listbox');
   const isCustomCombo = !['input', 'textarea', 'select'].includes(tag) && (e.getAttribute('role') === 'combobox' || e.getAttribute('aria-haspopup') === 'listbox');
   const hasDatalist = tag === 'input' && !!e.getAttribute('list');
   const domIdx = (frameIndex === -1 && !inShadow && !isCustomCombo) ? topIndex++ : -1;
   let frameLocalIndex = -1;
   if (!isCustomCombo && frameIndex >= 0) {
     const fk = String(frameIndex);
     frameLocalIndex = frameLocalNativeCounts[fk] || 0;
     frameLocalNativeCounts[fk] = frameLocalIndex + 1;
   }
   let customComboIndex = -1;
   if (isCustomCombo) {
     const fk = String(frameIndex);
     customComboIndex = frameLocalComboCounts[fk] || 0;
     frameLocalComboCounts[fk] = customComboIndex + 1;
   }
   const baseType = isCustomCombo ? 'combobox' : (tag === 'input' ? (e.type || 'text').toLowerCase() : tag);
   const type = (hasDatalist || isAriaInputCombo) ? 'combobox' : baseType;
   const hasRects = e.getClientRects().length > 0;
   const hasVisibleLabel = Array.from(e.labels || []).some(l => l.getClientRects().length > 0);
   let visibleAncestor = false;
   const parent = e.parentElement;
   if (parent && parent.getClientRects && parent.getClientRects().length > 0) {
     const pStyle = win.getComputedStyle(parent);
     if (pStyle.display !== 'none' && pStyle.visibility !== 'hidden') {
       visibleAncestor = true;
     }
   }
   const visuallyHiddenInteractive = !hasRects && (
     (['checkbox', 'radio', 'file'].includes(type) && (hasVisibleLabel || visibleAncestor))
   );
   const isDisabledAttr = !!e.disabled || e.getAttribute('aria-disabled') === 'true';
   const disabled = isDisabledAttr || (!hasRects && !visuallyHiddenInteractive);
   const styleTextSecurity = win.getComputedStyle(e).getPropertyValue('-webkit-text-security');
   const masked = ['disc', 'circle', 'square'].includes(styleTextSecurity);
   const isDatepicker = type === 'date' || /datepicker|flatpickr|date-picker|daterange/i.test((e.className || '') + ' ' + (e.getAttribute('data-provide') || '') + ' ' + (e.getAttribute('placeholder') || ''));
   const triggersPostback = /__doPostBack|\.submit\(/i.test(e.getAttribute('onchange') || '');

   let options = [];
   if (tag === 'select') {
     options = Array.from(e.options).slice(0, 200).map(o => ({ value: o.value, label: clean(o.textContent), disabled: o.disabled }));
   } else if (hasDatalist) {
     const listEl = doc.getElementById(e.getAttribute('list'));
     if (listEl) {
       options = Array.from(listEl.querySelectorAll('option')).slice(0, 150).map(o => ({ value: o.value || clean(o.textContent), label: clean(o.label || o.textContent || o.value), disabled: false }));
     }
   } else if (isCustomCombo || isAriaInputCombo) {
     const controlsId = e.getAttribute('aria-controls') || e.getAttribute('aria-owns');
     const listbox = (controlsId && doc.getElementById(controlsId)) || e.closest('.field,.form-group,.form-field,[data-field]')?.querySelector('[role="listbox"]') || e.parentElement?.querySelector('[role="listbox"]');
     if (listbox) {
       options = Array.from(listbox.querySelectorAll('[role="option"]')).slice(0, 150).map(o => ({ value: clean(o.getAttribute('data-value') || o.textContent), label: clean(o.textContent), disabled: o.getAttribute('aria-disabled') === 'true' }));
     }
   }

   const label = getLabelText(e, doc, tag, type);
   const fieldset = e.closest('fieldset,[role="radiogroup"]');
   const groupLabel = fieldset ? clean(fieldset.querySelector('legend,[role="heading"],.group-label')?.textContent || '') : '';
   const sectionHeading = getNearestHeading(e);
   const hint = getHintText(e, doc);
   const required = !!e.required || e.getAttribute('aria-required') === 'true' || /\*\s*$/.test(label);

   const rec = {
     index: globalIdx,
     dom_index: domIdx,
     frame_index: frameIndex,
     frame_local_index: frameLocalIndex,
     custom_combo_index: customComboIndex,
     in_shadow: inShadow,
     tag,
     type,
     has_datalist: hasDatalist,
     is_custom_combobox: isCustomCombo || isAriaInputCombo,
     label,
     option_label: type === 'radio' ? label : '',
     group_label: groupLabel,
     group_name: type === 'radio' ? clean(e.name || '') : '',
     section_heading: sectionHeading,
     hint,
     placeholder: clean(e.getAttribute('placeholder') || ''),
     autocomplete: clean(e.getAttribute('autocomplete') || ''),
     pattern: clean(e.getAttribute('pattern') || ''),
     name: clean(e.name || e.getAttribute('data-name') || ''),
     id: clean(e.id || ''),
     required,
     disabled,
     visually_hidden_interactive: visuallyHiddenInteractive,
     readonly: !!e.readOnly || e.getAttribute('aria-readonly') === 'true',
     is_datepicker: isDatepicker,
     triggers_postback: triggersPostback,
     masked,
     max: e.max || '',
     min: e.min || '',
     maxlength: typeof e.maxLength === 'number' ? e.maxLength : -1,
     accept: e.accept || '',
     multiple: !!e.multiple,
     options,
   };
   if (type === 'radio' && rec.group_name) {
     if (!radioGroups.has(rec.group_name)) radioGroups.set(rec.group_name, []);
     radioGroups.get(rec.group_name).push(rec);
   }
   fields.push(rec);
 });

 for (const f of fields) {
   if (f.type === 'radio' && f.group_name && radioGroups.has(f.group_name)) {
     f.group_options = radioGroups.get(f.group_name).map(opt => ({
       field_id: 'f' + opt.index,
       option_label: opt.option_label || opt.label,
       disabled: opt.disabled,
     }));
   }
 }

 const actions = Array.from(document.querySelectorAll('button,input[type=submit],a[href]'))
   .filter(e => e.getClientRects().length && !e.disabled && e.getAttribute('role') !== 'combobox' && e.getAttribute('aria-haspopup') !== 'listbox')
   .slice(0, 80)
   .map((e, index) => ({
     index,
     tag: e.tagName.toLowerCase(),
     type: e.type || '',
     label: clean(e.innerText || e.value || e.getAttribute('aria-label')),
     href: e.tagName === 'A' ? e.href : '',
     form: e.form ? { action: e.form.action, method: e.form.method } : null,
   }));

 const bodyText = clean((document.body?.innerText || '').slice(0, 2500));
 const visiblePassword = fields.some(f => f.type === 'password' && !f.disabled);
 const nonAuthFields = fields.filter(f => !f.disabled && !['hidden', 'submit', 'button', 'reset', 'image', 'password'].includes(f.type) && !/username|user\s*id|login|otp|captcha|remember/i.test(f.label + ' ' + f.name));
 const loginGate = (visiblePassword && nonAuthFields.length <= 1) || (nonAuthFields.length === 0 && /\b(sign\s*in|log\s*in|login\s*to\s*continue|authentication\s*required)\b/i.test(bodyText) && actions.some(a => /sign\s*in|log\s*in|login/i.test(a.label)));
 const captchaWidget = !!document.querySelector('iframe[src*=recaptcha],iframe[src*=hcaptcha],iframe[src*=turnstile],.g-recaptcha,.h-captcha,[data-sitekey]');
 const otpField = !!document.querySelector('input[autocomplete="one-time-code"]') || fields.some(f => !f.disabled && /\b(otp|one[- ]time|2fa|verification\s*code)\b/i.test(f.label + ' ' + f.name + ' ' + f.placeholder));
 const captchaText = /\b(verify\s+you\s+are\s+human|complete\s+(?:the\s+)?captcha|enter\s+(?:the\s+)?captcha)\b/i.test(bodyText);
 const challenge = captchaWidget || otpField || captchaText;
 const handoffRequired = challenge || loginGate;
 const handoffReason = loginGate ? 'login_required' : (challenge ? 'captcha_or_otp' : '');

 const headingEl = document.querySelector('h1, h2, [role="heading"]');
 const stepEl = document.querySelector('[aria-current="step"], .step-indicator, .wizard-step, .progress-step');
 const editableCount = fields.filter(f => !f.disabled && !f.readonly && !['hidden', 'submit', 'button', 'reset', 'image'].includes(f.type)).length;
 const submittedNotice = editableCount === 0 && !handoffRequired && /(?:application\s*(?:already\s*)?submitted|thank\s*you\s*for\s*submitting|confirmation\s*(?:number|id))/i.test(bodyText);

 return {
   fields,
   actions,
   challenge,
   login_required: loginGate,
   otp_or_captcha: challenge,
   handoff_required: handoffRequired,
   handoff_reason: handoffReason,
   cross_origin_iframes: crossOriginIframes,
   page_title: clean(document.title),
   heading: clean(headingEl?.textContent || ''),
   step_indicator: clean(stepEl?.textContent || ''),
   already_submitted_notice: submittedNotice,
 };
}"""

SENSITIVE_URL_PART = re.compile(
    r"(?:^|[&?#/])(?:private|secret|token|password|passwd|auth|session|aadhaar|aadhar|apaar|pan|dob|phone|mobile|email|otp|cvv|ssn|key)=",
    re.I,
)


def target_url(value: str) -> tuple[str, str]:
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
            or len(value) > 500
            or not re.fullmatch(r"[a-zA-Z0-9.-]+", parsed.hostname)
            or re.search(r"(?:^|/)(?:login|signin|auth|checkout|payment|reset)(?:/|$)", parsed.path, re.I)
            or any(word in parsed.hostname.lower() for word in ("1password", "bitwarden", "lastpass", "dashlane", "keepersecurity"))
        ):
            raise ValueError
        if parsed.query:
            if len(parsed.query) > 250 or not re.fullmatch(r"[a-zA-Z0-9_=&.%+-]+", parsed.query):
                raise ValueError
            if SENSITIVE_URL_PART.search("?" + parsed.query) or detect_sensitive_data(parsed.query):
                raise ValueError
        if parsed.fragment and (not parsed.fragment.startswith("/") or len(parsed.fragment) > 200 or SENSITIVE_URL_PART.search("#" + parsed.fragment) or detect_sensitive_data(parsed.fragment)):
            raise ValueError
        try:
            ipaddress.ip_address(parsed.hostname)
        except ValueError:
            pass
        else:
            raise ValueError
        return value, "https://" + parsed.hostname.lower()
    except ValueError as exc:
        raise VaultError("Choose a public HTTPS form URL without credentials or sensitive parameters") from exc


def normalize(raw: dict[str, Any], url: str) -> dict[str, Any]:
    if raw.get("error"):
        raise VaultError("Live form exceeds the control limit")
    fields = []
    for field in raw["fields"]:
        identity = " ".join(str(field.get(k, "")) for k in ("label", "group_label", "name", "id"))
        kind = field["type"]
        reason = ""
        if field["masked"] or kind == "password" or PROTECTED.search(identity):
            reason = "Protected control: user completes passwords, OTP, CAPTCHA and payments"
        elif kind in {"hidden", "submit", "button", "reset", "image"} or field["disabled"] or (field["readonly"] and not field.get("is_datepicker")):
            reason = "Hidden, disabled, read-only or action control"
        elif kind not in {
            "text", "textarea", "email", "tel", "url", "number", "date",
            "datetime-local", "month", "time", "select", "combobox",
            "checkbox", "radio", "file", "color", "range",
        }:
            reason = "Custom control requires user handling"
        fields.append({
            **field,
            "field_id": "f" + str(field["index"]),
            "blocked_reason": reason,
            "declaration": bool(CONSENT.search(identity)),
        })
    actions = [{**action, "action_id": "a" + str(action["index"])} for action in raw["actions"]]
    metadata = {
        "url": url,
        "fields": fields,
        "actions": actions,
        "handoff_required": bool(raw.get("handoff_required", raw.get("challenge"))),
        "handoff_reason": str(raw.get("handoff_reason", "captcha_or_otp" if raw.get("challenge") else "")),
        "login_required": bool(raw.get("login_required", False)),
        "otp_or_captcha": bool(raw.get("otp_or_captcha", raw.get("challenge", False))),
        "cross_origin_iframes": list(raw.get("cross_origin_iframes") or []),
        "page_title": raw.get("page_title", ""),
        "heading": raw.get("heading", ""),
        "step_indicator": raw.get("step_indicator", ""),
        "already_submitted_notice": bool(raw.get("already_submitted_notice", False)),
    }
    return {**metadata, "schema_hash": fingerprint(metadata)}
