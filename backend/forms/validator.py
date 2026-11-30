"""Pre-fill, post-fill, cross-page consistency, and duplicate-submission validation."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.forms.mapper import parse_dob

CONSEQUENTIAL_PATTERN = re.compile(
    r"\b(?:university|college|admission|scholarship|entrance|jee|iat|exam|government|nta|passport|visa|financial|legal|undertaking)\b",
    re.I,
)
ALREADY_SUBMITTED_PATTERN = re.compile(
    r"\b(?:application\s*(?:already\s*)?submitted|thank\s*you\s*for\s*(?:your\s*)?submitting|confirmation\s*(?:number|id|receipt)|successfully\s*submitted)\b",
    re.I,
)


def is_consequential_application(url: str, page_title: str, heading: str, fields: list[dict[str, Any]]) -> bool:
    """Detect university/government/financial/consequential forms requiring guardian/parent review."""
    blob = " ".join([url, page_title, heading, *(f.get("label", "") for f in fields)])
    return bool(CONSEQUENTIAL_PATTERN.search(blob))


def validate_planned_mappings(
    inspection: dict[str, Any],
    planned: list[dict[str, Any]],
    session_history: dict[str, dict[str, Any]] | None = None,
    submitted_signatures: set[str] | None = None,
) -> dict[str, Any]:
    """Validate field values, constraints, attachments, cross-page consistency, and duplicate submission."""
    fields_by_id = {f["field_id"]: f for f in inspection.get("fields", [])}
    planned_by_id = {m["field_id"]: m for m in planned}
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    # 1. Duplicate submission check
    page_sig = f"{inspection.get('url', '')}::{inspection.get('schema_hash', '')}"
    if submitted_signatures and page_sig in submitted_signatures:
        errors.append({"field_id": "_form", "message": "This exact application page already had a submission attempt in this session. Confirm manually before submitting again."})
    if inspection.get("already_submitted_notice"):
        errors.append({"field_id": "_form", "message": "The website displays a submitted/confirmation notice. Do not submit a duplicate application."})

    # 2. Required fields & per-field constraints
    for fid, field in fields_by_id.items():
        if field.get("blocked_reason"):
            continue
        mapping = planned_by_id.get(fid)
        if field.get("required") and not field.get("has_value") and not mapping and field.get("type") != "radio":
            errors.append({"field_id": fid, "message": f"Required field '{field['label']}' is empty."})
        if not mapping:
            continue
        val = mapping.get("value", "")
        if field["type"] == "file":
            if not mapping.get("document_id"):
                errors.append({"field_id": fid, "message": f"Select a verified Vault document for '{field['label']}'."})
            continue
        if field["type"] in {"checkbox", "radio"}:
            continue
        text = str(val).strip()
        if not text:
            if field.get("required"):
                errors.append({"field_id": fid, "message": f"Required field '{field['label']}' cannot be blank."})
            continue

        max_len = field.get("maxlength")
        if isinstance(max_len, int) and max_len > 0 and len(text) > max_len:
            errors.append({"field_id": fid, "message": f"'{field['label']}' exceeds max length {max_len}."})

        label_low = (field.get("label", "") + " " + field.get("name", "")).lower()
        if (field["type"] == "email" or "email" in label_low) and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
            errors.append({"field_id": fid, "message": f"'{field['label']}' is not a valid email format."})
        if field["type"] == "tel" or re.search(r"\b(?:mobile|phone)\b", label_low):
            digits = re.sub(r"\D", "", text)
            if not 10 <= len(digits) <= 13:
                errors.append({"field_id": fid, "message": f"'{field['label']}' must have 10–13 digits."})
        if re.search(r"\b(?:pin\s*code|pincode|postal)\b", label_low) and re.fullmatch(r"\d+", text) and len(text) != 6:
            warnings.append({"field_id": fid, "message": f"Indian PIN codes are 6 digits (got {len(text)} for '{field['label']}')."})
        if field["type"] == "date":
            if not parse_dob(text):
                errors.append({"field_id": fid, "message": f"'{field['label']}' must be a valid calendar date."})
            elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
                try:
                    d = date.fromisoformat(text)
                    if field.get("min") and d < date.fromisoformat(field["min"]):
                        errors.append({"field_id": fid, "message": f"'{field['label']}' is before minimum date {field['min']}."})
                    if field.get("max") and d > date.fromisoformat(field["max"]):
                        errors.append({"field_id": fid, "message": f"'{field['label']}' is after maximum date {field['max']}."})
                except ValueError:
                    errors.append({"field_id": fid, "message": f"'{field['label']}' date could not be parsed."})
        if field["type"] == "number":
            try:
                num = Decimal(text)
                if field.get("min") and num < Decimal(str(field["min"])):
                    errors.append({"field_id": fid, "message": f"'{field['label']}' is below minimum {field['min']}."})
                if field.get("max") and num > Decimal(str(field["max"])):
                    errors.append({"field_id": fid, "message": f"'{field['label']}' exceeds maximum {field['max']}."})
            except InvalidOperation:
                errors.append({"field_id": fid, "message": f"'{field['label']}' must be a valid number."})

    # 3. Cross-page consistency checks (when multiple pages map to the same canonical vault_field_key)
    if session_history:
        for mapping in planned:
            vkey = mapping.get("vault_field_key")
            if not vkey:
                continue
            prev = session_history.get(vkey)
            if prev and prev.get("raw_digest") and mapping.get("raw_digest") and prev["raw_digest"] != mapping["raw_digest"]:
                warnings.append({
                    "field_id": mapping["field_id"],
                    "message": f"Cross-page inconsistency detected for '{vkey}': differs from an earlier page in this application.",
                })

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "consequential": is_consequential_application(
            inspection.get("url", ""),
            inspection.get("page_title", ""),
            inspection.get("heading", ""),
            inspection.get("fields", []),
        ),
    }
