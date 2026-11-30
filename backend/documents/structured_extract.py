"""Structured, offline profile-candidate extraction for Private Vault document intake.

Runs strictly locally inside the isolated private worker or unlocked vault flow.
Never guesses missing digits, never merges Class 10 and Class 12 blocks, and
never emits extracted sensitive values into logs.
"""

from __future__ import annotations

import re
from typing import Any

from backend.vault.profile import SPEC_BY_KEY, mask_value

_KEY_SEP = re.compile(r"^([A-Za-z0-9()/'&., -]{2,80}?)\s*(?::|\t|\s{2,}|\||–|-)\s+(.+)$")

_CLASS10_SECTION_RE = re.compile(
    r"\b(?:10th|class\s*10|class\s*x\b|matric(?:ulation)?|\bssc\b|high\s*school)\b", re.I
)
_CLASS12_SECTION_RE = re.compile(
    r"\b(?:12th|class\s*12|class\s*xii\b|senior\s*secondary|intermediate|\bhsc\b|10\s*\+\s*2)\b", re.I
)
_PRESENT_ADDR_RE = re.compile(r"\bpresent\s*address|correspondence\s*address|current\s*address\b", re.I)
_PERM_ADDR_RE = re.compile(r"\bpermanent\s*address\b", re.I)

# Direct label -> canonical key rules (context-free or unambiguous)
_DIRECT_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(?:legal\s+)?(?:candidate(?:'s)?|applicant(?:'s)?|student(?:'s)?)\s*name$|^full\s*name$", re.I), "personal.legal_name"),
    (re.compile(r"^(?:preferred|nick)\s*name$", re.I), "personal.preferred_name"),
    (re.compile(r"^(?:date\s*of\s*birth|dob|birth\s*date)$", re.I), "personal.dob"),
    (re.compile(r"^gender$|^sex$", re.I), "personal.gender"),
    (re.compile(r"^nationality$", re.I), "personal.nationality"),
    (re.compile(r"^category$|^social\s*category$", re.I), "personal.category"),
    (re.compile(r"^(?:e-?mail(?:\s*address|\s*id)?|personal\s*email)$", re.I), "personal.email"),
    (re.compile(r"^(?:student|candidate|personal|applicant)?\s*(?:mobile|phone|contact)(?:\s*(?:no\.?|number))?$", re.I), "personal.student_mobile"),
    (re.compile(r"^(?:parent|guardian|father|mother)(?:'s)?\s*(?:mobile|phone|contact)(?:\s*(?:no\.?|number))?$", re.I), "family.parent_mobile"),
    (re.compile(r"^place\s*of\s*residence$|^residence\s*type$", re.I), "personal.residence_type"),
    (re.compile(r"^father(?:'s)?\s*(?:full\s*)?name$", re.I), "family.father_name"),
    (re.compile(r"^father(?:'s)?\s*occupation$", re.I), "family.father_occupation"),
    (re.compile(r"^father(?:'s)?\s*qualification$", re.I), "family.father_qualification"),
    (re.compile(r"^mother(?:'s)?\s*(?:full\s*)?name$", re.I), "family.mother_name"),
    (re.compile(r"^mother(?:'s)?\s*occupation$", re.I), "family.mother_occupation"),
    (re.compile(r"^mother(?:'s)?\s*qualification$", re.I), "family.mother_qualification"),
    (re.compile(r"^guardian(?:'s)?\s*name$", re.I), "family.guardian_name"),
    (re.compile(r"^annual\s*family\s*income$|^family\s*income$", re.I), "additional.annual_family_income"),
    (re.compile(r"^(?:identity\s*verification\s*method|verification\s*mode)$", re.I), "identity.digilocker_method"),
    (re.compile(r"^(?:aadhaar|aadhar)(?:\s*(?:no\.?|number|id))?$", re.I), "identity.aadhaar_number"),
    (re.compile(r"^(?:apaar|abc)(?:\s*(?:id|no\.?|number))?$", re.I), "identity.apaar_id"),
    (re.compile(r"^passport(?:\s*(?:no\.?|number))?$", re.I), "identity.passport_number"),
    (re.compile(r"^(?:state\s*where\s*class\s*12|12th\s*appearing\s*state)", re.I), "education.class12.exam_state"),
]

_ADDR_SUBFIELD_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^(?:premises|house|building|street)(?:\s*(?:no\.?|name))?$", re.I), "premises"),
    (re.compile(r"^locality$|^village$|^town$|^post\s*office$", re.I), "locality"),
    (re.compile(r"^district$", re.I), "district"),
    (re.compile(r"^state$", re.I), "state"),
    (re.compile(r"^country$", re.I), "country"),
    (re.compile(r"^pin(?:\s*code)?$|^postal\s*code$|^zip$", re.I), "pin"),
    (re.compile(r"^(?:present\s*|permanent\s*)?address(?:\s*line)?$", re.I), "address_line"),
]

_EDU_SUBFIELD_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^qualification$", re.I), "qualification"),
    (re.compile(r"^pass(?:ing)?\s*status$", re.I), "pass_status"),
    (re.compile(r"^(?:expected\s*)?(?:year\s*of\s*passing|passing\s*year)$", re.I), "passing_year"),
    (re.compile(r"^school(?:/college)?\s*name$", re.I), "school_name"),
    (re.compile(r"^school(?:/college)?\s*address$", re.I), "school_address"),
    (re.compile(r"^school\s*locality$", re.I), "school_locality"),
    (re.compile(r"^school\s*district$", re.I), "school_district"),
    (re.compile(r"^school\s*state$", re.I), "school_state"),
    (re.compile(r"^school\s*location$", re.I), "school_location"),
    (re.compile(r"^school\s*type$", re.I), "school_type"),
    (re.compile(r"^qualifying\s*exam(?:ination)?\s*state$", re.I), "exam_state"),
    (re.compile(r"^qualifying\s*exam(?:ination)?\s*district$", re.I), "exam_district"),
    (re.compile(r"^(?:school\s*)?pin(?:\s*code)?$", re.I), "school_pin"),
    (re.compile(r"^board(?:\s*name)?$|^name\s*of\s*board$", re.I), "board"),
    (re.compile(r"^result\s*mode$", re.I), "result_mode"),
    (re.compile(r"^(?:obtained\s*marks|marks\s*obtained)$", re.I), "obtained_marks"),
    (re.compile(r"^(?:total|maximum)\s*marks$", re.I), "total_marks"),
    (re.compile(r"^percentage(?:\s*of\s*marks)?$|^%\s*marks$", re.I), "percentage"),
    (re.compile(r"^(?:registration|enrollment|roll)\s*(?:no\.?|number)$|^roll\s*no\.?$", re.I), "roll_number"),
]


def _clean_pair(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 400:
        return None
    if ":" in stripped:
        left, right = stripped.split(":", 1)
        left_c, right_c = left.strip(), right.strip()
        if 1 <= len(left_c) <= 100 and right_c:
            return left_c, right_c
    match = _KEY_SEP.match(stripped)
    if match:
        left_c, right_c = match.group(1).strip(), match.group(2).strip()
        if 1 <= len(left_c) <= 100 and right_c:
            return left_c, right_c
    return None


def _is_masked_or_incomplete_id(value: str) -> bool:
    if re.search(r"[xX*]{3,}", value):
        return True
    digits = re.sub(r"\D", "", value)
    return len(digits) != 12


def _map_label_to_key(label: str, edu_ctx: str, addr_ctx: str) -> str | None:
    clean = " ".join(label.split())
    if re.search(r"\b(?:health|diabetic|diabetes|medical|illness|disability)\b", clean, re.I):
        return None
    for pattern, key in _DIRECT_RULES:
        if pattern.search(clean):
            return key

    # Explicit 10th/12th inline prefix overrides ambient section context
    inline_ctx = edu_ctx
    if _CLASS10_SECTION_RE.search(clean) and not _CLASS12_SECTION_RE.search(clean):
        inline_ctx = "class10"
        stripped_label = _CLASS10_SECTION_RE.sub("", clean).strip(" :-")
    elif _CLASS12_SECTION_RE.search(clean):
        inline_ctx = "class12"
        stripped_label = _CLASS12_SECTION_RE.sub("", clean).strip(" :-")
    else:
        stripped_label = clean

    if inline_ctx in {"class10", "class12"}:
        for pattern, suffix in _EDU_SUBFIELD_RULES:
            if pattern.search(stripped_label):
                if inline_ctx == "class12" and suffix == "passing_year":
                    candidate_key = "education.class12.expected_passing_year"
                else:
                    candidate_key = f"education.{inline_ctx}.{suffix}"
                if candidate_key in SPEC_BY_KEY:
                    return candidate_key

    prefix = "permanent" if addr_ctx == "permanent" else "present"
    for pattern, suffix in _ADDR_SUBFIELD_RULES:
        if pattern.search(clean):
            candidate_key = f"personal.{prefix}_{suffix}"
            if candidate_key in SPEC_BY_KEY:
                return candidate_key
    if clean.casefold() == "country":
        return "personal.country"
    return None


def extract_structured_candidates(segments: list[dict[str, str]], doc_type: str = "other") -> dict[str, Any]:
    """Extract generic label/value pairs plus structured Personal Vault profile candidates."""
    raw_candidates: list[dict[str, str]] = []
    profile_map: dict[str, dict[str, Any]] = {}

    edu_ctx = "class10" if doc_type == "class10_marksheet" else "class12" if doc_type == "class12_marksheet" else ""
    addr_ctx = "present"

    for segment in segments:
        location = str(segment.get("location") or "Document")
        lines = str(segment.get("text") or "").splitlines()
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
            if _PRESENT_ADDR_RE.search(stripped):
                addr_ctx = "present"
            elif _PERM_ADDR_RE.search(stripped):
                addr_ctx = "permanent"
            if _CLASS12_SECTION_RE.search(stripped):
                edu_ctx = "class12"
            elif _CLASS10_SECTION_RE.search(stripped):
                edu_ctx = "class10"

            pair = _clean_pair(stripped)
            if pair is None and idx + 1 < len(lines):
                # Check simple wrapped value on next line when current line is a known header label
                nxt = lines[idx + 1].strip()
                if nxt and ":" not in nxt and _map_label_to_key(stripped, edu_ctx, addr_ctx):
                    pair = (stripped, nxt)
            if not pair:
                # Special inline Aadhaar / APAAR scan when doc_type or explicit keyword appears
                if (doc_type == "aadhaar" or re.search(r"\baadhaar|aadhar|uidai\b", stripped, re.I)) and "identity.aadhaar_number" not in profile_map:
                    match = re.search(r"\b(\d{4}[\s-]?\d{4}[\s-]?\d{4})\b", stripped)
                    if match and not re.search(r"[xX*]{4}", stripped):
                        digits = re.sub(r"\D", "", match.group(1))
                        formatted = f"{digits[:4]} {digits[4:8]} {digits[8:]}"
                        spec = SPEC_BY_KEY["identity.aadhaar_number"]
                        profile_map["identity.aadhaar_number"] = {
                            "field_key": "identity.aadhaar_number",
                            "section": spec["section"],
                            "label": spec["label"],
                            "value": formatted,
                            "masked_value": mask_value(formatted, True),
                            "sensitive": True,
                            "source_location": location,
                            "extraction_confidence": 0.85,
                            "verification_status": "extracted_unconfirmed",
                            "auto_reuse": False,
                            "requires_confirmation": True,
                        }
                if (doc_type == "apaar" or re.search(r"\bapaar|abc\s*id\b", stripped, re.I)) and "identity.apaar_id" not in profile_map:
                    match = re.search(r"\b(\d{12}|\d{3}[-\s]\d{3}[-\s]\d{3}[-\s]\d{3})\b", stripped)
                    if match and not re.search(r"[xX*]{4}", stripped):
                        digits = re.sub(r"\D", "", match.group(1))
                        spec = SPEC_BY_KEY["identity.apaar_id"]
                        profile_map["identity.apaar_id"] = {
                            "field_key": "identity.apaar_id",
                            "section": spec["section"],
                            "label": spec["label"],
                            "value": digits,
                            "masked_value": mask_value(digits, True),
                            "sensitive": True,
                            "source_location": location,
                            "extraction_confidence": 0.85,
                            "verification_status": "extracted_unconfirmed",
                            "auto_reuse": False,
                            "requires_confirmation": True,
                        }
                continue

            label, value = pair
            if len(raw_candidates) < 100:
                raw_candidates.append({"label": label, "value": value, "location": location})

            key = _map_label_to_key(label, edu_ctx, addr_ctx)
            if not key or key in profile_map:
                continue
            spec = SPEC_BY_KEY[key]
            if key in {"identity.aadhaar_number", "identity.apaar_id"}:
                if _is_masked_or_incomplete_id(value):
                    continue
                digits = re.sub(r"\D", "", value)
                value = f"{digits[:4]} {digits[4:8]} {digits[8:]}" if key == "identity.aadhaar_number" else digits
            sensitive = bool(spec["sensitive"])
            profile_map[key] = {
                "field_key": key,
                "section": spec["section"],
                "label": spec["label"],
                "value": value,
                "masked_value": mask_value(value, sensitive=sensitive),
                "sensitive": sensitive,
                "source_location": location,
                "extraction_confidence": 0.9 if ":" in stripped else 0.78,
                "verification_status": "extracted_unconfirmed",
                "auto_reuse": False,
                "requires_confirmation": True,
            }

    return {
        "candidates": raw_candidates[:100],
        "profile_candidates": list(profile_map.values()),
    }
