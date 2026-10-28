"""Read field metadata without values, rendering, scripting, or arbitrary regex execution."""

import re
from datetime import date
from decimal import Decimal
from html.parser import HTMLParser
from typing import Any

MAX_MARKUP = 32_000
PROTECTED = re.compile(r"password|passwd|passcode|captcha|\botp\b|one.?time.?code|two.?factor|\bcvv\b|\bcvc\b|credit.?card|card.?number|cc-", re.IGNORECASE)
PRIVATE = re.compile(r"address|phone|mobile|e.?mail|birth|\bdob\b|aadhaar|aadhar|\bpan\b|passport|ssn|bank|account.?number|private.?id|national.?id|registration.?number|application.?number|roll.?number|candidate.?id|student.?id", re.IGNORECASE)
CONSENT = re.compile(r"signature|declaration|consent|agree|accept.?terms", re.IGNORECASE)
SUPPORTED = {"text", "textarea", "number", "date", "select"}


def normalize_fields(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from backend.storage.memories import detect_sensitive_data

    if not 1 <= len(raw) <= 30:
        raise ValueError("Review requires 1–30 controls in one selected form")
    result = []
    for number, item in enumerate(raw):
        kind = str(item.get("type", "text")).lower()
        label = str(item.get("label") or item.get("name") or item.get("id") or f"Field {number + 1}").strip()
        identity = " ".join(str(item.get(key, "")) for key in ("label", "name", "id", "autocomplete"))
        if kind == "password" or item.get("masked") or PROTECTED.search(identity):
            raise ValueError("Protected authentication or payment form: manual handling required")
        if len(label) > 200 or any(len(str(item.get(key, ""))) > 120 for key in ("name", "id")):
            raise ValueError("Field metadata exceeds the review limit")
        if kind in {"hidden", "submit", "button", "reset", "image"}:
            continue
        reason = ""
        options = item.get("options", [])
        if CONSENT.search(identity):
            reason = "Consent, declaration, or signature requires manual handling in the source form"
        elif kind in {"email", "tel"} or PRIVATE.search(identity):
            reason = "Private field: enter it manually in the source form; vault-to-form transfer is unavailable"
        elif kind not in SUPPORTED:
            reason = "Attachment, consent, choice-group, or custom control requires manual handling"
        elif item.get("disabled") or item.get("readonly"):
            reason = "Disabled or read-only control"
        elif item.get("pattern") or item.get("multiple"):
            reason = "Custom pattern or multiple selection requires manual validation"
        elif kind == "select" and (not options or len(options) > 40):
            reason = "Select options unavailable or exceed the 40-option limit"
        if not isinstance(options, list) or any(not isinstance(option, dict) for option in options):
            raise ValueError("Invalid select metadata")
        safe_options: list[dict[str, Any]] = [{"value": str(option.get("value", "")), "label": str(option.get("label", "")), "disabled": bool(option.get("disabled"))} for option in options[:40]]
        if detect_sensitive_data(identity) or any(detect_sensitive_data(str(option[key])) for option in safe_options for key in ("value", "label")) or any(detect_sensitive_data(str(item.get(key, ""))) for key in ("min", "max")):
            raise ValueError("Sensitive field metadata: manual handling required")
        if any(len(option["value"]) > 100 or len(option["label"]) > 100 for option in safe_options):
            reason = "Select option text exceeds the review limit"
            safe_options = []
        length = str(item.get("maxlength") or "250")
        max_length = min(250, int(length)) if length.isdigit() else 250
        if max_length == 0:
            reason = "Control does not accept text (maximum length is zero)"
        limits = {key: str(item.get(key) or "")[:50] for key in ("min", "max")}
        result.append({"field_id": f"f{number}", "label": label, "name": str(item.get("name", "")),
                       "dom_id": str(item.get("id", "")), "type": kind, "required": bool(item.get("required")),
                       "max_length": max_length, "options": safe_options, "blocked_reason": reason, **limits})
    if not result:
        raise ValueError("No reviewable form controls found")
    return result


class FormMarkupParser(HTMLParser):
    def __init__(self, form_index: int) -> None:
        super().__init__(convert_charrefs=True)
        self.controls: list[dict[str, Any]] = []
        self.form_index = form_index
        self.form_count = 0
        self.current_form = -1
        self.ignored = 0
        self.labels: dict[str, str] = {}
        self.active_label: dict[str, Any] | None = None
        self.active_control: dict[str, Any] | None = None
        self.active_option: dict[str, Any] | None = None
        self.inside_textarea = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.inside_textarea:
            return
        attributes = dict(attrs)
        if tag in {"script", "style"}:
            self.ignored += 1
        if self.ignored:
            return
        if tag == "iframe":
            raise ValueError("Embedded forms require manual inspection")
        if tag == "form":
            self.current_form = self.form_count
            self.form_count += 1
        if tag == "label":
            self.active_label = {"for": attributes.get("for", ""), "text": "", "controls": []}
        if tag in {"input", "textarea", "select"}:
            # Existing values, selected/checked states, and textarea content are never read.
            control: dict[str, Any] = {key: attributes.get(key, "") for key in ("name", "id", "autocomplete", "maxlength", "min", "max")}
            control.update(type=attributes.get("type", "text") if tag == "input" else tag,
                           required="required" in attributes, disabled="disabled" in attributes,
                           readonly="readonly" in attributes, pattern="pattern" in attributes,
                           multiple="multiple" in attributes, options=[], form=self.current_form)
            control["masked"] = "text-security" in str(attributes.get("style", "")).lower()
            self.controls.append(control)
            if len(self.controls) > 100:
                raise ValueError("Markup contains too many controls")
            if self.active_label is not None:
                self.active_label["controls"].append(control)
            self.active_control = control if tag == "select" else None
            self.inside_textarea = tag == "textarea"
        if tag == "option" and self.active_control is not None:
            self.active_option = {"value": attributes.get("value"), "label": "", "disabled": "disabled" in attributes}

    def handle_endtag(self, tag: str) -> None:
        if self.inside_textarea and tag != "textarea":
            return
        if tag in {"script", "style"}:
            self.ignored = max(0, self.ignored - 1)
        if self.ignored:
            return
        if tag == "label" and self.active_label is not None:
            text = " ".join(self.active_label["text"].split())
            if self.active_label["for"]:
                self.labels[self.active_label["for"]] = text
            for control in self.active_label["controls"]:
                control["label"] = text
            self.active_label = None
        if tag == "option" and self.active_option is not None and self.active_control is not None:
            option = self.active_option
            self.active_control["options"].append({"value": option["value"] if option["value"] is not None else option["label"], "label": option["label"].strip(), "disabled": option["disabled"]})
            self.active_option = None
        if tag == "select":
            self.active_control = None
        if tag == "textarea":
            self.inside_textarea = False
        if tag == "form":
            self.current_form = -1

    def handle_data(self, data: str) -> None:
        if self.ignored or self.inside_textarea:
            return
        if self.active_label is not None and self.active_control is None and not self.inside_textarea:
            self.active_label["text"] += data
        if self.active_option is not None:
            self.active_option["label"] += data

    def fields(self) -> list[dict[str, Any]]:
        if self.form_count and self.form_index >= self.form_count:
            raise ValueError("Selected form index is unavailable")
        controls = [item for item in self.controls if item["form"] == (self.form_index if self.form_count else -1)]
        for item in controls:
            item["label"] = self.labels.get(str(item.get("id")), item.get("label", ""))
        return normalize_fields(controls)


def inspect_markup(markup: str, form_index: int = 0) -> list[dict[str, Any]]:
    if not isinstance(markup, str) or not 1 <= len(markup) <= MAX_MARKUP or not 0 <= form_index <= 9:
        raise ValueError("Choose 1–32,000 markup characters and a form index from 0 to 9")
    parser = FormMarkupParser(form_index)
    parser.feed(markup)
    parser.close()
    return parser.fields()


def target_value(field: dict[str, Any], quote: str) -> str:
    if field["blocked_reason"]:
        raise ValueError("This field requires manual handling outside JARVIS")
    if not 1 <= len(quote.strip()) <= field["max_length"]:
        raise ValueError("Proposed value is empty or exceeds the field length")
    value = quote.strip()
    if field["type"] == "select":
        matches: set[str] = {str(option["value"]) for option in field["options"] if not option["disabled"] and (value == option["value"] or value.casefold() == option["label"].casefold())}
        if len(matches) != 1:
            raise ValueError("Proposed value does not identify one allowed option")
        return matches.pop()
    if field["type"] in {"number", "date"}:
        try:
            if field["type"] == "number":
                if not re.fullmatch(r"-?\d{1,9}(?:\.\d{1,6})?", value):
                    raise ValueError
                numeric = Decimal(value)
                if field["min"] and numeric < Decimal(field["min"]):
                    raise ValueError
                if field["max"] and numeric > Decimal(field["max"]):
                    raise ValueError
            else:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    raise ValueError
                parsed_date = date.fromisoformat(value)
                if field["min"] and parsed_date < date.fromisoformat(field["min"]):
                    raise ValueError
                if field["max"] and parsed_date > date.fromisoformat(field["max"]):
                    raise ValueError
        except Exception as exc:
            raise ValueError("Value does not satisfy the numeric/date format or bounds") from exc
    return value
