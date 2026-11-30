"""Intelligent, deterministic field mapping from Personal Vault to live form DOM controls.

Never invents missing values, never confuses legal vs preferred names, student vs
parent contacts, or Class 10 vs Class 12 records, and never uses explored exams as
proof of qualification.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

# Synonym tables for safe select/radio option matching
OPTION_SYNONYMS: dict[str, set[str]] = {
    "male": {"male", "m", "boy"},
    "female": {"female", "f", "girl"},
    "other": {"other", "others", "non-binary", "third gender"},
    "general": {"general", "gen", "ur", "unreserved", "open"},
    "obc": {"obc", "obc-ncl", "other backward class"},
    "sc": {"sc", "scheduled caste"},
    "st": {"st", "scheduled tribe"},
    "ews": {"ews", "general-ews", "economically weaker section"},
    "india": {"india", "in", "ind", "bharat"},
    "indian": {"indian", "india"},
    "rural": {"rural", "village"},
    "urban": {"urban", "city", "town"},
    "passed": {"passed", "pass", "completed"},
    "appearing": {"appearing", "pursuing", "enrolled", "current"},
    "percentage": {"percentage", "percent", "%", "marks"},
    "cgpa": {"cgpa", "grade", "gpa"},
    "uttar pradesh": {"uttar pradesh", "up", "u.p."},
    "digilocker": {"digilocker", "digi locker"},
}

MONTH_NAMES = [
    ("01", "1", "jan", "january"),
    ("02", "2", "feb", "february"),
    ("03", "3", "mar", "march"),
    ("04", "4", "apr", "april"),
    ("05", "5", "may", "may"),
    ("06", "6", "jun", "june"),
    ("07", "7", "jul", "july"),
    ("08", "8", "aug", "august"),
    ("09", "9", "sep", "sept", "september"),
    ("10", "10", "oct", "october"),
    ("11", "11", "nov", "november"),
    ("12", "12", "dec", "december"),
]


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def parse_dob(raw: str) -> tuple[str, str, str] | None:
    """Parse common DOB formats into (dd, mm, yyyy)."""
    text = str(raw or "").strip()
    m = re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if m:
        yyyy, mm, dd = m.group(1), int(m.group(2)), int(m.group(3))
        if 1 <= mm <= 12 and 1 <= dd <= 31:
            return f"{dd:02d}", f"{mm:02d}", yyyy
    m = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", text)
    if m:
        first, second, yyyy = int(m.group(1)), int(m.group(2)), m.group(3)
        # Prefer DD-MM-YYYY unless second > 12 and first <= 12 (MM/DD/YYYY)
        if second > 12 and 1 <= first <= 12:
            mm, dd = first, second
        else:
            dd, mm = first, second
        if 1 <= mm <= 12 and 1 <= dd <= 31:
            return f"{dd:02d}", f"{mm:02d}", yyyy
    return None


def format_date_for_field(raw_dob: str, field: dict[str, Any]) -> str:
    """Adapt DOB string to HTML5 date or hint-requested text format."""
    parsed = parse_dob(raw_dob)
    if not parsed:
        return raw_dob
    dd, mm, yyyy = parsed
    if field.get("type") == "date":
        return f"{yyyy}-{mm}-{dd}"
    hint = " ".join(str(field.get(k, "")) for k in ("label", "placeholder", "hint", "pattern")).lower()
    if "yyyy-mm-dd" in hint or "yyyy/mm/dd" in hint:
        sep = "/" if "yyyy/mm/dd" in hint else "-"
        return f"{yyyy}{sep}{mm}{sep}{dd}"
    if "mm/dd/yyyy" in hint or "mm-dd-yyyy" in hint:
        sep = "-" if "mm-dd-yyyy" in hint else "/"
        return f"{mm}{sep}{dd}{sep}{yyyy}"
    if "dd/mm/yyyy" in hint:
        return f"{dd}/{mm}/{yyyy}"
    if "dd-mm-yyyy" in hint:
        return f"{dd}-{mm}-{yyyy}"
    return raw_dob


def match_option(value: str, options: list[dict[str, Any]], *, aliases: set[str] | None = None) -> tuple[str | None, list[dict[str, str]]]:
    """Match a stored value against dropdown/radio options unambiguously.

    Returns (matched_value, available_choices). If matched_value is None, caller
    should treat the selection as ambiguous or unmatched and present choices.
    """
    enabled = [opt for opt in options if not opt.get("disabled") and str(opt.get("value", "")).strip() != ""]
    if not enabled:
        return None, []
    choices_info = [{"value": str(opt.get("value", "")), "label": str(opt.get("label", ""))} for opt in enabled]
    needle = str(value or "").strip()
    if not needle:
        return None, choices_info

    # 1. Exact value or label match
    exact = [
        str(opt["value"])
        for opt in enabled
        if str(opt.get("value", "")).strip().casefold() == needle.casefold()
        or str(opt.get("label", "")).strip().casefold() == needle.casefold()
    ]
    if len(exact) == 1:
        return exact[0], choices_info

    # 2. Normalized & synonym match
    norm_needle = _norm(needle)
    syn_set = set(aliases or ()) | {norm_needle}
    for group in OPTION_SYNONYMS.values():
        if norm_needle in group:
            syn_set |= group

    matched = [
        str(opt["value"])
        for opt in enabled
        if _norm(str(opt.get("label", ""))) in syn_set or _norm(str(opt.get("value", ""))) in syn_set
    ]
    if len(matched) == 1:
        return matched[0], choices_info

    # 3. Careful partial match only when unambiguous (e.g., "CBSE I (CBSE INTERNATIONAL)" -> "CBSE International")
    if len(norm_needle) >= 4:
        partial = [
            str(opt["value"])
            for opt in enabled
            if len(_norm(str(opt.get("label", "")))) >= 3
            and (norm_needle in _norm(str(opt.get("label", ""))) or _norm(str(opt.get("label", ""))) in norm_needle)
        ]
        if len(partial) == 1:
            return partial[0], choices_info

    return None, choices_info


def _classify_file_intent(context_text: str) -> str | None:
    text = context_text.lower()
    if re.search(r"\b(?:photo|photograph|passport\s*size|headshot|candidate\s*image|profile\s*pic)\b", text):
        return "photograph"
    if re.search(r"\b(?:signature|candidate\s*sign)\b", text):
        return "signature"
    if re.search(r"\b(?:10th|class\s*10|class\s*x\b|ssc|matric)\b", text) and re.search(r"\b(?:mark\s*sheet|marksheet|certificate|result|transcript|grade)\b", text):
        return "class10_marksheet"
    if re.search(r"\b(?:12th|class\s*12|class\s*xii\b|hsc|senior\s*secondary|intermediate|10\s*\+\s*2)\b", text) and re.search(r"\b(?:mark\s*sheet|marksheet|certificate|result|transcript|admit|hall\s*ticket)\b", text):
        return "class12_marksheet"
    if re.search(r"\b(?:aadhaar|aadhar|uidai)\b", text):
        return "aadhaar"
    if re.search(r"\b(?:apaar|abc\s*id)\b", text):
        return "apaar"
    if re.search(r"\bdigilocker\b", text):
        return "digilocker"
    if re.search(r"\bpassport\b", text):
        return "passport"
    if re.search(r"\bbirth\s*certificate\b", text):
        return "birth_certificate"
    if re.search(r"\bschool\s*(?:id|identity)\b", text):
        return "school_id"
    if re.search(r"\b(?:application|confirmation)\b", text):
        return "application_record"
    if re.search(r"\bcertificate\b", text):
        return "certificate"
    return None


def _file_accept_ok(accept: str, filename: str, mime_type: str) -> bool:
    if not accept or not accept.strip():
        return True
    tokens = [part.strip().lower() for part in accept.split(",") if part.strip()]
    suffix = Path(filename).suffix.lower()
    mime = (mime_type or "").lower()
    for token in tokens:
        if token == "*/*":
            return True
        if token.startswith(".") and suffix == token:
            return True
        if token.endswith("/*") and mime.startswith(token[:-1]):
            return True
        if "/" in token and mime == token:
            return True
    return False


def _context_string(field: dict[str, Any]) -> str:
    parts = [
        str(field.get("section_heading", "")),
        str(field.get("group_label", "")),
        str(field.get("label", "")),
        str(field.get("name", "")),
        str(field.get("id", "")),
        str(field.get("placeholder", "")),
        str(field.get("hint", "")),
    ]
    return " ".join(p for p in parts if p).strip()


def _detect_education_level(field: dict[str, Any]) -> str:
    ctx = _context_string(field)
    is_10 = bool(re.search(r"\b(?:10th|xth|class\s*10|class\s*x\b|ssc|matric(?:ulation)?)\b", ctx, re.I)) or (
        bool(re.search(r"\bsecondary\b", ctx, re.I)) and not bool(re.search(r"\bsenior\s*secondary\b", ctx, re.I))
    )
    is_12 = bool(re.search(r"\b(?:12th|xiith|class\s*12|class\s*xii\b|hsc|senior\s*secondary|intermediate|10\s*\+\s*2)\b", ctx, re.I))
    if is_10 and not is_12:
        return "class10"
    if is_12 and not is_10:
        return "class12"
    if is_10 and is_12:
        return "ambiguous"
    return ""


def _resolve_field_key(
    field: dict[str, Any],
    by_key: dict[str, dict[str, Any]],
) -> tuple[str | None, str, dict[str, Any] | None]:
    """Return (vault_field_key_or_special, status_note, metadata_override)."""
    label = str(field.get("label") or field.get("group_label") or field.get("name") or "").strip()
    label_low = label.lower()
    # Field-local identity (excludes page/section heading so unrelated heading words never hijack a control)
    local_parts = [
        str(field.get("group_label", "")),
        str(field.get("label", "")),
        str(field.get("name", "")),
        str(field.get("id", "")),
        str(field.get("placeholder", "")),
        str(field.get("hint", "")),
    ]
    local_low = " ".join(p for p in local_parts if p).lower().strip()
    ctx = _context_string(field)
    ctx_low = ctx.lower()
    ac = str(field.get("autocomplete", "")).lower()

    # 1. Health / medical: ALWAYS ask fresh, never auto-fill
    if re.search(r"\b(?:health|medical|diabet|illness|disease|disability|pwd|benchmark\s*disab|chronic|allergy)\b", local_low):
        return "__ASK_FRESH_HEALTH__", "Health/medical questions are asked fresh per application and never auto-filled from historical records.", None

    # 2. Financial / annual income: sensitive, requires explicit confirmation
    if re.search(r"\b(?:annual\s*family\s*income|family\s*income|household\s*income|parent(?:s)?\s*income)\b", local_low):
        return "additional.annual_family_income", "Sensitive financial information: confirm whether this recorded income is still current.", None

    # 3. Identity numbers
    if re.search(r"\b(?:aadhaar|aadhar|uidai)\b", local_low):
        return "identity.aadhaar_number", "Sensitive government ID: explicit authorization required before sharing.", None
    if re.search(r"\b(?:apaar|abc\s*id)\b", local_low):
        return "identity.apaar_id", "Sensitive academic ID: explicit authorization required before sharing.", None
    if re.search(r"\bpassport\b", local_low) and not re.search(r"photo|size|image", local_low):
        return "identity.passport_number", "Sensitive identity number: explicit authorization required.", None
    if re.search(r"\b(?:identity\s*verification\s*method|verification\s*mode|digilocker\s*method)\b", local_low):
        return "identity.digilocker_method", "", None

    # 4. Legal vs Preferred Name & First/Middle/Last Name splitting
    if re.search(r"\b(?:preferred\s*name|nick\s*name|nickname|informal\s*name|known\s*as)\b", local_low):
        return "personal.preferred_name", "Informal preferred name (never substituted for official legal name).", None
    if re.search(r"\bfather\b", ctx_low) and re.search(r"\bname\b", local_low) and not re.search(r"\b(?:mother|guardian\s*relation)\b", local_low):
        return "family.father_name", "", None
    if re.search(r"\bmother\b", ctx_low) and re.search(r"\bname\b", local_low):
        return "family.mother_name", "", None
    if re.search(r"\bguardian\b", ctx_low) and re.search(r"\bname\b", local_low):
        if "family.guardian_name" in by_key:
            return "family.guardian_name", "", None
        if "family.father_name" in by_key:
            return "family.father_name", "Mapped from Father's full name as parent/guardian; confirm before filling.", {"requires_confirmation": True}
    if (re.search(r"\bfirst\s*name\b|\bgiven\s*name\b", label_low) or ac == "given-name") and "personal.legal_name" in by_key and not re.search(r"\bfather|mother|guardian\b", ctx_low):
        return "__FIRST_NAME__", "First token of legal candidate name.", None
    if (re.search(r"\blast\s*name\b|\bsurname\b|\bfamily\s*name\b", label_low) or ac == "family-name") and "personal.legal_name" in by_key and not re.search(r"\bfather|mother|guardian\b", ctx_low):
        return "__LAST_NAME__", "Surname token of legal candidate name.", None
    if (re.search(r"\bmiddle\s*name\b", label_low) or ac == "additional-name") and "personal.legal_name" in by_key and not re.search(r"\bfather|mother|guardian\b", ctx_low):
        return "__MIDDLE_NAME__", "", None
    if (
        re.search(r"\b(?:legal|candidate|applicant|student|full)\s*name\b|^name$", label_low)
        or (re.search(r"\bname\b", label_low) and not re.search(r"\b(?:father|mother|guardian|school|board|exam|institution|college|university|user|file|document)\b", local_low))
        or ac == "name"
    ):
        return "personal.legal_name", "", None

    # 5. Family Occupations & Qualifications
    if re.search(r"\bfather\b", ctx_low) and re.search(r"\boccupation|profession|job\b", local_low):
        return "family.father_occupation", "", None
    if re.search(r"\bfather\b", ctx_low) and re.search(r"\bqualification|education\b", local_low):
        return "family.father_qualification", "", None
    if re.search(r"\bmother\b", ctx_low) and re.search(r"\boccupation|profession|job\b", local_low):
        return "family.mother_occupation", "", None
    if re.search(r"\bmother\b", ctx_low) and re.search(r"\bqualification|education\b", local_low):
        return "family.mother_qualification", "", None

    # 6. Contact Information (strict separation between student & parent/guardian mobile)
    if (re.search(r"\b(?:e-?mail|mail\s*id)\b", local_low) or field.get("type") == "email" or ac == "email") and not re.search(r"\b(?:parent|father|mother|guardian|alternate|emergency)\b", local_low):
        return "personal.email", "", None
    if re.search(r"\b(?:mobile|phone|cell|telephone|contact\s*(?:no\.?|number|phone)|whatsapp\s*(?:no\.?|number))\b", local_low) or field.get("type") == "tel" or ac == "tel":
        is_parent = bool(re.search(r"\b(?:parent|guardian|father|mother|emergency|alternate)\b", ctx_low))
        is_student = bool(re.search(r"\b(?:student|candidate|applicant|personal|your|self)\b", ctx_low))
        if is_parent and not is_student:
            return "family.parent_mobile", "", None
        if is_student and not is_parent:
            return "personal.student_mobile", "", None
        if "personal.student_mobile" in by_key and "family.parent_mobile" in by_key:
            return "__AMBIGUOUS_PHONE__", "Specify whether this field expects your student mobile or parent/guardian mobile.", None
        if "personal.student_mobile" in by_key:
            return "personal.student_mobile", "Confirm student mobile is intended here.", {"requires_confirmation": True}
        if "family.parent_mobile" in by_key:
            return "family.parent_mobile", "Confirm parent/guardian mobile is intended here.", {"requires_confirmation": True}

    # 7. DOB & Split DOB (Day / Month / Year)
    if re.search(r"\b(?:date\s*of\s*birth|\bdob\b|birth\s*date|birthdate)\b", local_low) or ac == "bday":
        return "personal.dob", "", None
    if re.search(r"\b(?:birth|dob)\b", ctx_low):
        if re.search(r"\bday\b", label_low) or ac == "bday-day":
            return "__DOB_DAY__", "", None
        if re.search(r"\bmonth\b", label_low) or ac == "bday-month":
            return "__DOB_MONTH__", "", None
        if re.search(r"\byear\b", label_low) or ac == "bday-year":
            return "__DOB_YEAR__", "", None

    # 8. Core identity attributes
    if re.search(r"\b(?:gender|sex)\b", local_low) and not re.search(r"father|mother", local_low):
        return "personal.gender", "", None
    if re.search(r"\bnationality|citizenship\b", local_low):
        return "personal.nationality", "", None
    if re.search(r"\b(?:category|caste\s*category|social\s*category|reservation)\b", local_low):
        return "personal.category", "", None
    if re.search(r"\b(?:place\s*of\s*residence|residence\s*type|area\s*type)\b", local_low):
        return "personal.residence_type", "", None

    # 9. Education Records (Strict Class 10 vs Class 12 Separation & Interests Guard)
    if re.search(r"\b(?:score|rank|percentile|marks\s*obtained\s*in\s*(?:jee|iat|sat|ielts))\b", local_low) and re.search(r"\b(?:jee|iat|sat|ielts)\b", ctx_low):
        return "__NO_INVENTED_SCORE__", "Explored exams are not proof of scores or qualifications.", None
    if re.search(r"\b(?:academic\s*interest|research\s*interest|field\s*of\s*interest|intended\s*major|preferred\s*(?:subject|stream))\b", local_low):
        return "education.interests", "Recorded academic interests (not a formal qualification).", None

    edu_level = _detect_education_level(field)
    edu_attr: str | None = None
    if re.search(r"\b(?:board|university\s*board)\b", local_low):
        edu_attr = "board"
    elif re.search(r"\b(?:school|college|institution)\s*name\b|\bname\s*of\s*school\b", local_low):
        edu_attr = "school_name"
    elif re.search(r"\b(?:school|college)\s*address\b", local_low):
        edu_attr = "school_address"
    elif re.search(r"\b(?:school|college)\s*(?:locality|town|village)\b", local_low):
        edu_attr = "school_locality"
    elif re.search(r"\b(?:school|college)\s*district\b|\bqualifying\s*exam(?:ination)?\s*district\b", local_low):
        edu_attr = "school_district" if "school" in local_low else "exam_district"
    elif re.search(r"\b(?:school|college)\s*state\b|\bqualifying\s*exam(?:ination)?\s*state\b|\bstate\s*where\s*class\s*12\b", local_low):
        edu_attr = "school_state" if "school" in local_low else "exam_state"
    elif re.search(r"\b(?:school|college)\s*pin(?:\s*code)?\b", local_low):
        edu_attr = "school_pin"
    elif re.search(r"\b(?:school|college)\s*location\b", local_low):
        edu_attr = "school_location"
    elif re.search(r"\b(?:school|college)\s*type\b", local_low):
        edu_attr = "school_type"
    elif re.search(r"\b(?:pass(?:ing)?\s*status|appearing)\b", local_low):
        edu_attr = "pass_status"
    elif re.search(r"\b(?:passing\s*year|year\s*of\s*passing|expected\s*(?:passing\s*)?year)\b", local_low):
        edu_attr = "passing_year"
    elif re.search(r"\bresult\s*mode\b", local_low):
        edu_attr = "result_mode"
    elif re.search(r"\b(?:obtained\s*marks|marks\s*obtained|marks\s*secured)\b", local_low):
        edu_attr = "obtained_marks"
    elif re.search(r"\b(?:total\s*marks|maximum\s*marks|max\s*marks)\b", local_low):
        edu_attr = "total_marks"
    elif re.search(r"\b(?:percentage|%\s*of\s*marks)\b", local_low):
        edu_attr = "percentage"
    elif re.search(r"\b(?:roll|registration|enrollment)\s*(?:no\.?|number)\b", local_low):
        edu_attr = "roll_number"
    elif re.search(r"\bqualifying\s*exam(?:ination)?\b", local_low):
        edu_attr = "qualification"

    if edu_attr:
        if edu_level == "class10":
            return f"education.class10.{edu_attr}", "", None
        if edu_level == "class12":
            if edu_attr == "passing_year":
                edu_attr = "expected_passing_year"
            key = f"education.class12.{edu_attr}"
            if key not in by_key and edu_attr == "school_district" and "education.class12.exam_district" in by_key:
                key = "education.class12.exam_district"
            if key not in by_key and edu_attr == "school_state" and "education.class12.exam_state" in by_key:
                key = "education.class12.exam_state"
            return key, "", None
        return "__AMBIGUOUS_EDU__", f"Specify whether '{label}' refers to Class 10 or Class 12.", {"edu_attr": edu_attr}

    # 10. Address Fields (Present vs Permanent, never invent premises or assume same without confirmation)
    is_perm = bool(re.search(r"\bpermanent\b", ctx_low))
    is_pres = bool(re.search(r"\bpresent|correspondence|current|mailing\b", ctx_low))

    addr_attr: str | None = None
    if re.search(r"\b(?:premises|house\s*no|flat|apartment|building|street\s*address)\b", local_low) or ac in {"address-line1", "street-address"}:
        addr_attr = "premises"
    elif re.search(r"\b(?:locality|village|town|post\s*office|sub-?locality|area)\b", local_low):
        addr_attr = "locality"
    elif re.search(r"\b(?:district|city)\b", local_low) or ac == "address-level2":
        addr_attr = "district"
    elif re.search(r"\b(?:state|province)\b", local_low) or ac == "address-level1":
        addr_attr = "state"
    elif re.search(r"\b(?:pin\s*code|pincode|postal\s*code|zip(?:\s*code)?)\b", local_low) or ac == "postal-code":
        addr_attr = "pin"
    elif re.search(r"\bcountry\b", local_low) or ac in {"country", "country-name"}:
        addr_attr = "country"
    elif re.search(r"\baddress\b", label_low) and not re.search(r"\bschool|email\b", local_low):
        addr_attr = "address_line"

    if addr_attr:
        perm_key = f"personal.permanent_{addr_attr}"
        pres_key = f"personal.present_{addr_attr}"
        if addr_attr == "country" and pres_key not in by_key and "personal.country" in by_key:
            pres_key = "personal.country"
        if is_perm:
            if perm_key in by_key:
                return perm_key, "", None
            if pres_key in by_key:
                return pres_key, "Permanent address is not separately stored; confirm if Present Address applies here.", {"requires_confirmation": True}
            return perm_key, "Permanent address field not stored in Personal Vault.", None
        if is_pres or addr_attr in {"locality", "district", "state", "pin", "country", "premises", "address_line"}:
            return pres_key, "", None

    return None, "", None


def map_form_fields(
    inspection: dict[str, Any],
    profile_fields: list[dict[str, Any]],
    documents_meta: list[dict[str, Any]],
    session_filled: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce structured per-field mappings, missing questions, conflicts, and summaries."""
    by_key = {item["field_key"]: item for item in profile_fields if item.get("value")}
    docs_by_type: dict[str, list[dict[str, Any]]] = {}
    for doc in documents_meta:
        docs_by_type.setdefault(str(doc.get("doc_type", "other")), []).append(doc)

    mapped_fields: list[dict[str, Any]] = []
    seen_radio_groups: set[str] = set()
    session_filled = session_filled or {}

    for field in inspection.get("fields", []):
        fid = field["field_id"]
        if field.get("blocked_reason"):
            mapped_fields.append({
                "field_id": fid,
                "label": field["label"],
                "type": field["type"],
                "required": bool(field.get("required")),
                "status": "manual_only",
                "reason": field["blocked_reason"],
            })
            continue

        # Collapse radio group buttons into one logical question when group_name exists
        group_name = field.get("group_name") or ""
        if field.get("type") == "radio" and group_name:
            if group_name in seen_radio_groups:
                continue
            seen_radio_groups.add(group_name)
            group_options = [
                {
                    "value": opt.get("field_id", fid),
                    "label": opt.get("option_label") or opt.get("label") or "",
                    "disabled": bool(opt.get("disabled")),
                }
                for opt in field.get("group_options", [])
            ]
            logical_field = {
                **field,
                "label": field.get("group_label") or field["label"],
                "options": group_options,
                "is_radio_group": True,
            }
        else:
            logical_field = field

        # File upload controls: match strictly by doc_type, never loosely by filename
        if logical_field["type"] == "file":
            intent = _classify_file_intent(_context_string(logical_field))
            matching_docs = docs_by_type.get(intent, []) if intent else []
            compatible = [
                d for d in matching_docs if _file_accept_ok(logical_field.get("accept", ""), d["name"], d.get("mime_type", ""))
            ]
            if len(compatible) == 1:
                doc = compatible[0]
                mapped_fields.append({
                    "field_id": fid,
                    "label": logical_field["label"],
                    "type": "file",
                    "required": bool(logical_field.get("required")),
                    "status": "needs_confirmation",
                    "document_id": doc["document_id"],
                    "document_name": doc["name"],
                    "doc_type": doc["doc_type"],
                    "proposed_value": doc["name"],
                    "masked_value": doc["name"],
                    "source": f"Vault document ({doc['doc_type']})",
                    "verification_status": doc.get("verification_status", "verified"),
                    "requires_confirmation": True,
                    "reason": f"Matched verified vault document type '{doc['doc_type']}'. Confirm upload authorization.",
                })
            elif len(compatible) > 1:
                mapped_fields.append({
                    "field_id": fid,
                    "label": logical_field["label"],
                    "type": "file",
                    "required": bool(logical_field.get("required")),
                    "status": "ambiguous",
                    "choices": [{"document_id": d["document_id"], "label": f"{d['name']} ({d['doc_type']})"} for d in compatible],
                    "reason": f"Multiple vault documents match '{intent}'. Choose the exact file to upload.",
                })
            else:
                mapped_fields.append({
                    "field_id": fid,
                    "label": logical_field["label"],
                    "type": "file",
                    "required": bool(logical_field.get("required")),
                    "status": "missing",
                    "expected_doc_type": intent or "other",
                    "reason": (
                        f"Missing required document type '{intent}' (accept: {logical_field.get('accept') or 'any'}). Upload it to the Private Vault."
                        if intent
                        else "Select the exact supporting document from Private Vault."
                    ),
                })
            continue

        # Consent / declaration checkboxes always require manual/explicit confirmation
        if logical_field.get("declaration"):
            mapped_fields.append({
                "field_id": fid,
                "label": logical_field["label"],
                "type": logical_field["type"],
                "required": bool(logical_field.get("required")),
                "status": "needs_confirmation",
                "requires_confirmation": True,
                "reason": "Declaration/consent requires explicit confirmation by you.",
            })
            continue

        # Already verified in current session DOM
        if fid in session_filled and logical_field.get("has_value"):
            mapped_fields.append({
                "field_id": fid,
                "label": logical_field["label"],
                "type": logical_field["type"],
                "required": bool(logical_field.get("required")),
                "status": "already_filled",
                "proposed_value": session_filled[fid].get("masked_value", ""),
                "source": session_filled[fid].get("source", "Current session"),
            })
            continue

        key, note, override = _resolve_field_key(logical_field, by_key)

        if key == "__ASK_FRESH_HEALTH__":
            mapped_fields.append({
                "field_id": fid,
                "label": logical_field["label"],
                "type": logical_field["type"],
                "required": bool(logical_field.get("required")),
                "status": "missing",
                "ask_fresh": True,
                "reason": note,
            })
            continue

        if key == "__NO_INVENTED_SCORE__":
            mapped_fields.append({
                "field_id": fid,
                "label": logical_field["label"],
                "type": logical_field["type"],
                "required": bool(logical_field.get("required")),
                "status": "interest_not_qualification",
                "reason": note,
            })
            continue

        if key == "__AMBIGUOUS_PHONE__":
            choices = []
            for k, tag in (("personal.student_mobile", "Student mobile"), ("family.parent_mobile", "Parent/guardian mobile")):
                if k in by_key:
                    choices.append({"field_key": k, "label": f"{tag}: {by_key[k]['value']}", "value": by_key[k]["value"]})
            mapped_fields.append({
                "field_id": fid,
                "label": logical_field["label"],
                "type": logical_field["type"],
                "required": bool(logical_field.get("required")),
                "status": "ambiguous",
                "choices": choices,
                "reason": note,
            })
            continue

        if key == "__AMBIGUOUS_EDU__":
            attr = (override or {}).get("edu_attr", "")
            choices = []
            for lvl, lbl in (("class10", "Class 10"), ("class12", "Class 12")):
                cand_key = f"education.{lvl}.{'expected_passing_year' if lvl == 'class12' and attr == 'passing_year' else attr}"
                if cand_key in by_key:
                    choices.append({"field_key": cand_key, "label": f"{lbl}: {by_key[cand_key]['value']}", "value": by_key[cand_key]["value"]})
            mapped_fields.append({
                "field_id": fid,
                "label": logical_field["label"],
                "type": logical_field["type"],
                "required": bool(logical_field.get("required")),
                "status": "ambiguous" if choices else "missing",
                "choices": choices,
                "reason": note if choices else f"No matching Class 10 or Class 12 '{attr}' record found in Private Vault.",
            })
            continue

        # Handle derived token keys (__FIRST_NAME__, __LAST_NAME__, __DOB_*__)
        derived_value: str | None = None
        source_rec: dict[str, Any] | None = None
        if key in {"__FIRST_NAME__", "__MIDDLE_NAME__", "__LAST_NAME__"}:
            source_rec = by_key.get("personal.legal_name")
            if source_rec:
                tokens = source_rec["value"].split()
                if key == "__FIRST_NAME__" and tokens:
                    derived_value = tokens[0]
                elif key == "__LAST_NAME__" and len(tokens) >= 2:
                    derived_value = tokens[-1]
                elif key == "__MIDDLE_NAME__" and len(tokens) >= 3:
                    derived_value = " ".join(tokens[1:-1])
        elif key in {"__DOB_DAY__", "__DOB_MONTH__", "__DOB_YEAR__"}:
            source_rec = by_key.get("personal.dob")
            if source_rec:
                parsed = parse_dob(source_rec["value"])
                if parsed:
                    dd, mm, yyyy = parsed
                    derived_value = dd if key == "__DOB_DAY__" else mm if key == "__DOB_MONTH__" else yyyy
        elif key:
            source_rec = by_key.get(key)
            if source_rec:
                derived_value = source_rec["value"]

        if not source_rec or not derived_value:
            mapped_fields.append({
                "field_id": fid,
                "label": logical_field["label"],
                "type": logical_field["type"],
                "required": bool(logical_field.get("required")),
                "vault_field_key": key if key and not key.startswith("__") else "",
                "status": "missing",
                "reason": note or f"No verified value stored in Personal Vault for '{logical_field['label']}'.",
            })
            continue

        # Format dates and match options
        final_value: Any = derived_value
        target_field_id = fid
        if key in {"personal.dob"}:
            final_value = format_date_for_field(derived_value, logical_field)

        if logical_field["type"] in {"select", "combobox"} or logical_field.get("is_radio_group"):
            aliases: set[str] = set()
            if key == "__DOB_MONTH__":
                for group in MONTH_NAMES:
                    if derived_value in group:
                        aliases |= set(group)
            elif key == "__DOB_DAY__":
                aliases.add(str(int(derived_value)))
            matched_opt, choices = match_option(str(final_value), logical_field.get("options", []), aliases=aliases)
            if matched_opt is None:
                mapped_fields.append({
                    "field_id": fid,
                    "label": logical_field["label"],
                    "type": logical_field["type"],
                    "required": bool(logical_field.get("required")),
                    "vault_field_key": source_rec["field_key"],
                    "status": "ambiguous",
                    "proposed_value": "" if source_rec.get("sensitive") else str(final_value),
                    "choices": choices[:40],
                    "reason": f"Vault value does not unambiguously match the form's options for '{logical_field['label']}'. Select one option below.",
                })
                continue
            if logical_field.get("is_radio_group"):
                target_field_id = matched_opt
                final_value = True
            else:
                final_value = matched_opt

        discrepancy = source_rec.get("discrepancy")
        requires_conf = bool(
            source_rec.get("requires_confirmation")
            or source_rec.get("sensitive")
            or source_rec.get("verification_status") != "verified"
            or discrepancy
            or (override or {}).get("requires_confirmation")
        )
        reasons = [r for r in (note, discrepancy.get("note") if isinstance(discrepancy, dict) else "") if r]
        if discrepancy:
            reasons.append(f"Alternate source record: {discrepancy.get('alternate_value')} ({discrepancy.get('alternate_source')}).")

        mapped_fields.append({
            "field_id": target_field_id,
            "group_field_id": fid if target_field_id != fid else "",
            "label": logical_field["label"],
            "type": logical_field["type"],
            "required": bool(logical_field.get("required")),
            "vault_field_key": source_rec["field_key"],
            "status": "needs_confirmation" if requires_conf else "auto_mapped",
            "proposed_value": "" if source_rec.get("sensitive") else final_value,
            "sensitive": bool(source_rec.get("sensitive")),
            "masked_value": source_rec.get("masked_value") if source_rec.get("sensitive") else str(final_value),
            "source": source_rec.get("source", "manual_intake"),
            "source_document_id": source_rec.get("source_document_id", ""),
            "verification_status": source_rec.get("verification_status", "verified"),
            "extraction_confidence": source_rec.get("extraction_confidence", 1.0),
            "date_last_confirmed": source_rec.get("date_last_confirmed", ""),
            "auto_reuse": bool(source_rec.get("auto_reuse", True)) and not requires_conf,
            "requires_confirmation": requires_conf,
            "discrepancy": discrepancy,
            "reason": " ".join(reasons).strip(),
        })

    counts = {
        "total_detected": len(mapped_fields),
        "auto_mapped": sum(1 for item in mapped_fields if item["status"] == "auto_mapped"),
        "already_filled": sum(1 for item in mapped_fields if item["status"] == "already_filled"),
        "needs_confirmation": sum(1 for item in mapped_fields if item["status"] == "needs_confirmation"),
        "ambiguous": sum(1 for item in mapped_fields if item["status"] == "ambiguous"),
        "missing": sum(1 for item in mapped_fields if item["status"] == "missing"),
        "manual_only": sum(1 for item in mapped_fields if item["status"] in {"manual_only", "interest_not_qualification"}),
    }
    return {"mappings": mapped_fields, "counts": counts}
