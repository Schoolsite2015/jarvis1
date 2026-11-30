"""Encrypted, field-level Personal Vault profile and intake schema.

All profile values, sources, verification metadata, and audit history are encrypted
at rest in vault.db using the current-user DPAPI-wrapped AES-256-GCM master key.
No personal values enter ordinary SQLite, model prompts, logs, or test fixtures.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.security import private_mode
from backend.vault.crypto import VaultError
from backend.vault.store import fingerprint

if TYPE_CHECKING:
    from backend.vault.service import VaultService

SECTIONS = ("personal", "family", "education", "identity", "additional")
VERIFICATION_STATUSES = ("unverified", "extracted_unconfirmed", "verified", "conflicted", "stale")
MAX_PROFILE_FIELDS = 160
MAX_FIELD_VALUE_LEN = 2048

# Canonical intake schema across the 5 organized sections.
# Contains ONLY field definitions and privacy defaults (no user data).
PROFILE_FIELD_SPECS: list[dict[str, Any]] = [
    # 1. Personal Information
    {"key": "personal.legal_name", "section": "personal", "subsection": "identity", "label": "Legal candidate name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.preferred_name", "section": "personal", "subsection": "identity", "label": "Preferred name (informal only)", "sensitive": False, "auto_reuse": False, "requires_confirmation": True},
    {"key": "personal.dob", "section": "personal", "subsection": "identity", "label": "Date of birth", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.gender", "section": "personal", "subsection": "identity", "label": "Gender", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.nationality", "section": "personal", "subsection": "identity", "label": "Nationality", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.country", "section": "personal", "subsection": "identity", "label": "Country", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.category", "section": "personal", "subsection": "identity", "label": "Category", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.email", "section": "personal", "subsection": "contact", "label": "Email address", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.student_mobile", "section": "personal", "subsection": "contact", "label": "Student personal mobile number", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.residence_type", "section": "personal", "subsection": "address_present", "label": "Place of residence (Rural/Urban)", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.present_premises", "section": "personal", "subsection": "address_present", "label": "Present address premises / house / street", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.present_locality", "section": "personal", "subsection": "address_present", "label": "Present address locality", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.present_district", "section": "personal", "subsection": "address_present", "label": "Present address district", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.present_state", "section": "personal", "subsection": "address_present", "label": "Present address state", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.present_country", "section": "personal", "subsection": "address_present", "label": "Present address country", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.present_pin", "section": "personal", "subsection": "address_present", "label": "Present address PIN code", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.present_address_line", "section": "personal", "subsection": "address_present", "label": "Present address full line", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.permanent_premises", "section": "personal", "subsection": "address_permanent", "label": "Permanent address premises / house / street", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.permanent_locality", "section": "personal", "subsection": "address_permanent", "label": "Permanent address locality", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.permanent_district", "section": "personal", "subsection": "address_permanent", "label": "Permanent address district", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.permanent_state", "section": "personal", "subsection": "address_permanent", "label": "Permanent address state", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.permanent_country", "section": "personal", "subsection": "address_permanent", "label": "Permanent address country", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.permanent_pin", "section": "personal", "subsection": "address_permanent", "label": "Permanent address PIN code", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "personal.permanent_address_line", "section": "personal", "subsection": "address_permanent", "label": "Permanent address full line", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    # 2. Family Information
    {"key": "family.father_name", "section": "family", "subsection": "father", "label": "Father's full name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.father_informal_name", "section": "family", "subsection": "father", "label": "Father's alternate/informal name", "sensitive": False, "auto_reuse": False, "requires_confirmation": True},
    {"key": "family.father_occupation", "section": "family", "subsection": "father", "label": "Father's occupation", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.father_qualification", "section": "family", "subsection": "father", "label": "Father's qualification", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.mother_name", "section": "family", "subsection": "mother", "label": "Mother's full name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.mother_occupation", "section": "family", "subsection": "mother", "label": "Mother's occupation", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.mother_qualification", "section": "family", "subsection": "mother", "label": "Mother's qualification", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.parent_mobile", "section": "family", "subsection": "contact", "label": "Parent/guardian mobile number", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.guardian_name", "section": "family", "subsection": "guardian", "label": "Guardian name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "family.guardian_relation", "section": "family", "subsection": "guardian", "label": "Guardian relationship", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    # 3. Educational Information (Class 10 and Class 12 strictly separated)
    {"key": "education.class10.qualification", "section": "education", "subsection": "class10", "label": "Class 10 qualification", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.pass_status", "section": "education", "subsection": "class10", "label": "Class 10 pass status", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.passing_year", "section": "education", "subsection": "class10", "label": "Class 10 passing year", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.school_name", "section": "education", "subsection": "class10", "label": "Class 10 school name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.school_address", "section": "education", "subsection": "class10", "label": "Class 10 school address", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.school_location", "section": "education", "subsection": "class10", "label": "Class 10 school location (Rural/Urban)", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.school_type", "section": "education", "subsection": "class10", "label": "Class 10 school type", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.exam_state", "section": "education", "subsection": "class10", "label": "Class 10 qualifying exam state", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.exam_district", "section": "education", "subsection": "class10", "label": "Class 10 qualifying exam district", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.school_pin", "section": "education", "subsection": "class10", "label": "Class 10 school PIN code", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.board", "section": "education", "subsection": "class10", "label": "Class 10 board name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.result_mode", "section": "education", "subsection": "class10", "label": "Class 10 result mode", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.obtained_marks", "section": "education", "subsection": "class10", "label": "Class 10 obtained marks", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.total_marks", "section": "education", "subsection": "class10", "label": "Class 10 total marks", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.percentage", "section": "education", "subsection": "class10", "label": "Class 10 percentage", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class10.roll_number", "section": "education", "subsection": "class10", "label": "Class 10 registration/roll number", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.qualification", "section": "education", "subsection": "class12", "label": "Class 12 qualification", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.pass_status", "section": "education", "subsection": "class12", "label": "Class 12 pass status", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.expected_passing_year", "section": "education", "subsection": "class12", "label": "Class 12 expected passing year", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_name", "section": "education", "subsection": "class12", "label": "Class 12 school name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_locality", "section": "education", "subsection": "class12", "label": "Class 12 school locality", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_district", "section": "education", "subsection": "class12", "label": "Class 12 school district", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_state", "section": "education", "subsection": "class12", "label": "Class 12 school state", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_pin", "section": "education", "subsection": "class12", "label": "Class 12 school PIN code", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_address", "section": "education", "subsection": "class12", "label": "Class 12 school address", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_location", "section": "education", "subsection": "class12", "label": "Class 12 school location (Rural/Urban)", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.school_type", "section": "education", "subsection": "class12", "label": "Class 12 school type", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.exam_state", "section": "education", "subsection": "class12", "label": "Class 12 appearing/qualifying state", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.exam_district", "section": "education", "subsection": "class12", "label": "Class 12 qualifying exam district", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.board", "section": "education", "subsection": "class12", "label": "Class 12 board name", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.result_mode", "section": "education", "subsection": "class12", "label": "Class 12 result mode", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.roll_number", "section": "education", "subsection": "class12", "label": "Class 12 registration/roll number", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.class12.qualifying_exam_description", "section": "education", "subsection": "class12", "label": "Class 12 qualifying examination description", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "education.interests", "section": "education", "subsection": "interests", "label": "Academic and future interests", "sensitive": False, "auto_reuse": False, "requires_confirmation": True, "never_auto_claim_qualification": True},
    {"key": "education.explored_exams", "section": "education", "subsection": "interests", "label": "Explored examinations (not qualification proof)", "sensitive": False, "auto_reuse": False, "requires_confirmation": True, "never_auto_claim_qualification": True},
    # 4. Identity Documents & Identifiers
    {"key": "identity.aadhaar_number", "section": "identity", "subsection": "government_ids", "label": "Aadhaar number", "sensitive": True, "auto_reuse": False, "requires_confirmation": True},
    {"key": "identity.apaar_id", "section": "identity", "subsection": "government_ids", "label": "APAAR ID", "sensitive": True, "auto_reuse": False, "requires_confirmation": True},
    {"key": "identity.digilocker_method", "section": "identity", "subsection": "government_ids", "label": "Identity verification method", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "identity.digilocker_reference", "section": "identity", "subsection": "government_ids", "label": "DigiLocker verified identifier", "sensitive": True, "auto_reuse": False, "requires_confirmation": True},
    {"key": "identity.passport_number", "section": "identity", "subsection": "government_ids", "label": "Passport number", "sensitive": True, "auto_reuse": False, "requires_confirmation": True},
    {"key": "identity.birth_certificate_number", "section": "identity", "subsection": "government_ids", "label": "Birth certificate registration number", "sensitive": True, "auto_reuse": False, "requires_confirmation": True},
    {"key": "identity.school_id_number", "section": "identity", "subsection": "school_ids", "label": "School ID card number", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    # 5. Additional Information
    {"key": "additional.annual_family_income", "section": "additional", "subsection": "financial", "label": "Annual family income", "sensitive": True, "auto_reuse": False, "requires_confirmation": True},
    {"key": "additional.scholarships", "section": "additional", "subsection": "scholarships", "label": "Scholarship information", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "additional.achievements", "section": "additional", "subsection": "achievements", "label": "Achievements", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "additional.extracurriculars", "section": "additional", "subsection": "extracurriculars", "label": "Extracurricular activities", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "additional.competitions", "section": "additional", "subsection": "competitions", "label": "Competition participation", "sensitive": False, "auto_reuse": True, "requires_confirmation": False},
    {"key": "additional.exam_scores", "section": "additional", "subsection": "scores", "label": "Verified examination scores", "sensitive": False, "auto_reuse": False, "requires_confirmation": True},
    {"key": "additional.other_details", "section": "additional", "subsection": "other", "label": "Other explicitly provided details", "sensitive": False, "auto_reuse": False, "requires_confirmation": True},
]

SPEC_BY_KEY: dict[str, dict[str, Any]] = {spec["key"]: spec for spec in PROFILE_FIELD_SPECS}


def mask_value(value: str, sensitive: bool = True) -> str:
    """Return a masked representation for HUD display, never exposing full confidential IDs."""
    text = str(value or "").strip()
    if not text or not sensitive:
        return text
    if len(text) <= 4:
        return "*" * len(text)
    if re.fullmatch(r"[\d\s-]+", text):
        digits = re.sub(r"\D", "", text)
        if len(digits) <= 4:
            return "*" * len(digits)
        tail = digits[-4:]
        if len(digits) == 12:
            return f"XXXX-XXXX-{tail}"
        return f"{'X' * (len(digits) - 4)}{tail}"
    return f"{'*' * max(4, len(text) - 4)}{text[-4:]}"


def validate_field_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize one profile field record prior to encrypted staging."""
    if not isinstance(raw, dict):
        raise VaultError("Invalid profile field entry")
    field_key = str(raw.get("field_key", "")).strip()
    if not re.fullmatch(r"[a-z][a-z0-9_.]{2,80}", field_key):
        raise VaultError("Invalid profile field key")
    if "health" in field_key.casefold() or "medical" in field_key.casefold() or "diabetes" in field_key.casefold():
        raise VaultError("Health and medical answers must be asked per application and cannot be permanently stored")

    spec = SPEC_BY_KEY.get(field_key)
    section = str(raw.get("section") or (spec["section"] if spec else field_key.split(".", 1)[0])).strip()
    if section not in SECTIONS:
        raise VaultError("Choose a valid personal vault section")
    subsection = str(raw.get("subsection") or (spec["subsection"] if spec else "custom")).strip()[:60]
    label = str(raw.get("label") or (spec["label"] if spec else field_key)).strip()
    if not 1 <= len(label) <= 120:
        raise VaultError("Profile field label must be 1–120 characters")

    value = str(raw.get("value", "")).strip()
    if not 1 <= len(value) <= MAX_FIELD_VALUE_LEN:
        raise VaultError("Profile field value must be 1–2048 characters")

    source = str(raw.get("source") or "manual_intake").strip()[:120]
    source_document_id = str(raw.get("source_document_id") or "").strip()[:64]
    source_location = str(raw.get("source_location") or "").strip()[:120]

    verification_status = str(raw.get("verification_status") or "verified").strip()
    if verification_status not in VERIFICATION_STATUSES:
        raise VaultError("Invalid field verification status")

    try:
        confidence = float(raw.get("extraction_confidence", 1.0))
    except (TypeError, ValueError) as exc:
        raise VaultError("Invalid extraction confidence") from exc
    if not 0.0 <= confidence <= 1.0:
        raise VaultError("Extraction confidence must be between 0 and 1")

    sensitive = bool(spec["sensitive"]) if spec else bool(raw.get("sensitive", False))
    if field_key in {"identity.aadhaar_number", "identity.apaar_id", "identity.passport_number", "identity.birth_certificate_number", "identity.digilocker_reference", "additional.annual_family_income"}:
        sensitive = True
    if raw.get("sensitive") is True:
        sensitive = True

    never_qual = bool(spec.get("never_auto_claim_qualification", False)) if spec else bool(raw.get("never_auto_claim_qualification", False))

    auto_reuse = bool(raw.get("auto_reuse", spec["auto_reuse"] if spec else True))
    requires_confirmation = bool(raw.get("requires_confirmation", spec["requires_confirmation"] if spec else False))

    discrepancy_raw = raw.get("discrepancy")
    discrepancy: dict[str, str] | None = None
    if isinstance(discrepancy_raw, dict) and str(discrepancy_raw.get("alternate_value", "")).strip():
        discrepancy = {
            "alternate_value": str(discrepancy_raw.get("alternate_value", "")).strip()[:500],
            "alternate_source": str(discrepancy_raw.get("alternate_source", "")).strip()[:120],
            "note": str(discrepancy_raw.get("note", "")).strip()[:300],
        }
        verification_status = "conflicted"

    # Security policy enforcement: unverified, conflicted, sensitive IDs, financial, or
    # explored-interests records can never auto-reuse silently without confirmation.
    if sensitive or verification_status != "verified" or discrepancy is not None or never_qual:
        auto_reuse = False
        requires_confirmation = True

    # Validate sensitive identifier digit length when supplied so incomplete digits are caught early.
    if field_key == "identity.aadhaar_number":
        digits = re.sub(r"[\s-]", "", value)
        if not re.fullmatch(r"\d{12}", digits):
            raise VaultError("Aadhaar number must contain exactly 12 digits; do not guess missing digits")
        value = f"{digits[:4]} {digits[4:8]} {digits[8:]}"
    elif field_key == "identity.apaar_id":
        digits = re.sub(r"[\s-]", "", value)
        if not re.fullmatch(r"\d{12}", digits):
            raise VaultError("APAAR ID must contain exactly 12 digits; do not guess missing digits")
        value = digits

    confirmed_at = str(raw.get("date_last_confirmed") or "")
    if verification_status == "verified" and not confirmed_at:
        confirmed_at = datetime.now(UTC).isoformat()

    return {
        "field_key": field_key,
        "section": section,
        "subsection": subsection,
        "label": label,
        "value": value,
        "source": source,
        "source_document_id": source_document_id,
        "source_location": source_location,
        "verification_status": verification_status,
        "extraction_confidence": round(confidence, 3),
        "date_last_confirmed": confirmed_at,
        "auto_reuse": auto_reuse,
        "requires_confirmation": requires_confirmation,
        "sensitive": sensitive,
        "discrepancy": discrepancy,
        "never_auto_claim_qualification": never_qual,
    }


def _check_batch_consistency(fields: list[dict[str, Any]]) -> None:
    by_key = {item["field_key"]: item for item in fields}
    obtained = by_key.get("education.class10.obtained_marks", {}).get("value")
    total = by_key.get("education.class10.total_marks", {}).get("value")
    pct = by_key.get("education.class10.percentage", {}).get("value")
    if obtained and total and pct:
        try:
            obt_f = float(obtained)
            tot_f = float(total)
            pct_f = float(str(pct).rstrip("% ").strip())
            if tot_f <= 0 or abs((obt_f / tot_f * 100.0) - pct_f) > 0.2:
                raise VaultError("Class 10 obtained marks, total marks, and percentage do not match")
        except ValueError as exc:
            if isinstance(exc, VaultError):
                raise
            raise VaultError("Class 10 marks and percentage must be numeric") from exc


class PrivateProfile:
    """Manages encrypted Personal Vault profile records with per-field metadata and masking."""

    def __init__(self, vault: VaultService) -> None:
        self.vault = vault

    @staticmethod
    def _aad(identity: str, field_key: str, updated_at: str) -> bytes:
        return json.dumps(["jarvis-private-profile-1", identity, field_key, updated_at]).encode()

    @staticmethod
    def _audit_aad(identity: str, event_id: str, created: str) -> bytes:
        return json.dumps(["jarvis-private-profile-audit-1", identity, event_id, created]).encode()

    @staticmethod
    def _ensure_tables(connection: Any) -> None:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS private_profile_fields("
            "field_key TEXT PRIMARY KEY, section TEXT NOT NULL, updated_at TEXT NOT NULL, "
            "nonce BLOB NOT NULL, cipher BLOB NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS private_profile_audit("
            "id TEXT PRIMARY KEY, operation_id TEXT NOT NULL, created TEXT NOT NULL, "
            "nonce BLOB NOT NULL, cipher BLOB NOT NULL)"
        )

    @classmethod
    def _encrypt_record(cls, lease: dict[str, Any], record: dict[str, Any], updated_at: str) -> tuple[bytes, bytes]:
        nonce = secrets.token_bytes(12)
        aad = cls._aad(lease["identity"], record["field_key"], updated_at)
        cipher = AESGCM(bytes(lease["key"])).encrypt(nonce, json.dumps({**record, "updated_at": updated_at}, sort_keys=True).encode(), aad)
        return nonce, cipher

    @classmethod
    def _decrypt_row(cls, lease: dict[str, Any], row: Any) -> dict[str, Any]:
        try:
            aad = cls._aad(lease["identity"], row["field_key"], row["updated_at"])
            data = json.loads(AESGCM(bytes(lease["key"])).decrypt(row["nonce"], row["cipher"], aad))
            if not isinstance(data, dict) or data.get("field_key") != row["field_key"]:
                raise ValueError
            return data
        except Exception as exc:
            raise VaultError("Personal profile integrity verification failed") from exc

    @staticmethod
    def schema() -> dict[str, Any]:
        """Return metadata-only schema grouped into the 5 onboarding sections."""
        grouped: dict[str, list[dict[str, Any]]] = {section: [] for section in SECTIONS}
        for spec in PROFILE_FIELD_SPECS:
            grouped[spec["section"]].append(dict(spec))
        return {"sections": list(SECTIONS), "fields": PROFILE_FIELD_SPECS, "grouped": grouped}

    def list_fields(self, client: str, capability: str, *, include_sensitive_raw: bool = False) -> list[dict[str, Any]]:
        """Return stored profile fields. Sensitive values are masked unless explicitly authorized internally."""
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            with self.vault.store.connect() as connection:
                exists = connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_profile_fields'").fetchone()
                if not exists:
                    return []
                rows = connection.execute(
                    "SELECT field_key, section, updated_at, nonce, cipher FROM private_profile_fields ORDER BY section, field_key LIMIT ?",
                    (MAX_PROFILE_FIELDS,),
                ).fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                record = self._decrypt_row(lease, row)
                sensitive = bool(record.get("sensitive", False))
                masked = mask_value(record["value"], sensitive=sensitive)
                entry = {
                    **{k: v for k, v in record.items() if k != "value"},
                    "masked_value": masked,
                    "has_value": bool(record.get("value")),
                    "record_hash": fingerprint({"field_key": row["field_key"], "updated_at": row["updated_at"], "cipher": row["cipher"].hex()}),
                }
                if include_sensitive_raw or not sensitive:
                    entry["value"] = record["value"]
                out.append(entry)
            self.vault.active(client, capability)
            return out

    def stage_batch(self, client: str, capability: str, raw_fields: list[dict[str, Any]]) -> dict[str, Any]:
        """Validate and encrypt a staged profile intake/update batch in memory."""
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            if len(self.vault.profile_drafts) >= 10:
                raise VaultError("Profile draft capacity reached; lock to discard drafts")
            if not isinstance(raw_fields, list) or not 1 <= len(raw_fields) <= 80:
                raise VaultError("Provide 1–80 profile fields to stage")
            normalized = [validate_field_payload(item) for item in raw_fields]
            keys = [item["field_key"] for item in normalized]
            if len(set(keys)) != len(keys):
                raise VaultError("Duplicate field keys in intake batch")
            _check_batch_consistency(normalized)
            draft_id = uuid.uuid4().hex
            nonce = secrets.token_bytes(12)
            aad = json.dumps(["jarvis-private-profile-draft-1", lease["identity"], draft_id]).encode()
            cipher = AESGCM(bytes(lease["key"])).encrypt(nonce, json.dumps(normalized, sort_keys=True).encode(), aad)
            draft_hash = hashlib.sha256(nonce + cipher).hexdigest()
            self.vault.active(client, capability)
            self.vault.profile_drafts[draft_id] = {
                "lease_id": lease["id"],
                "nonce": nonce,
                "cipher": cipher,
                "draft_hash": draft_hash,
                "summary": [
                    {
                        "field_key": item["field_key"],
                        "section": item["section"],
                        "label": item["label"],
                        "verification_status": item["verification_status"],
                        "sensitive": item["sensitive"],
                    }
                    for item in normalized
                ],
            }
            return {
                "draft_id": draft_id,
                "draft_hash": draft_hash,
                "lease_id": lease["id"],
                "field_count": len(normalized),
                "fields": self.vault.profile_drafts[draft_id]["summary"],
            }

    def commit_batch(self, client: str, capability: str, args: dict[str, str], operation_id: str | None = None) -> dict[str, Any]:
        """Preview or atomically save an encrypted profile intake/update batch."""
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            draft = self.vault.profile_drafts.get(args.get("draft_id", ""))
            if (
                not draft
                or draft["lease_id"] != lease["id"]
                or args.get("lease_id") != lease["id"]
                or draft["draft_hash"] != args.get("draft_hash")
            ):
                raise VaultError("Profile intake draft expired or changed; stage again")
            if not operation_id:
                return {
                    "description": "Save these verified/reviewed personal vault profile fields encrypted in local AppData storage. Sensitive identifiers remain masked in HUD and require explicit authorization before sharing with any website.",
                    "draft_id": args["draft_id"],
                    "field_count": len(draft["summary"]),
                    "fields": draft["summary"],
                }
            aad = json.dumps(["jarvis-private-profile-draft-1", lease["identity"], args["draft_id"]]).encode()
            fields: list[dict[str, Any]] = json.loads(AESGCM(bytes(lease["key"])).decrypt(draft["nonce"], draft["cipher"], aad))
            now = datetime.now(UTC).isoformat()
            with self.vault.store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                self._ensure_tables(connection)
                existing_keys = {row[0] for row in connection.execute("SELECT field_key FROM private_profile_fields")}
                new_keys = {item["field_key"] for item in fields}
                if len(existing_keys | new_keys) > MAX_PROFILE_FIELDS:
                    raise VaultError("Personal profile capacity reached")
                for item in fields:
                    nonce, cipher = self._encrypt_record(lease, item, now)
                    connection.execute(
                        "INSERT INTO private_profile_fields(field_key, section, updated_at, nonce, cipher) VALUES(?,?,?,?,?) "
                        "ON CONFLICT(field_key) DO UPDATE SET section=excluded.section, updated_at=excluded.updated_at, nonce=excluded.nonce, cipher=excluded.cipher",
                        (item["field_key"], item["section"], now, nonce, cipher),
                    )
                    stored = connection.execute(
                        "SELECT field_key, section, updated_at, nonce, cipher FROM private_profile_fields WHERE field_key=?",
                        (item["field_key"],),
                    ).fetchone()
                    if not stored or bytes(stored["cipher"]) != cipher:
                        raise VaultError("Profile field write verification failed")
                event_id = uuid.uuid4().hex
                audit_payload = json.dumps(
                    {
                        "action": "upsert_batch",
                        "field_keys": sorted(new_keys),
                        "sources": sorted({item["source"] for item in fields}),
                        "operation_id": operation_id,
                    },
                    sort_keys=True,
                ).encode()
                a_nonce = secrets.token_bytes(12)
                a_cipher = AESGCM(bytes(lease["key"])).encrypt(a_nonce, audit_payload, self._audit_aad(lease["identity"], event_id, now))
                connection.execute("INSERT INTO private_profile_audit VALUES(?,?,?,?,?)", (event_id, operation_id, now, a_nonce, a_cipher))
                self.vault.active(client, capability)
            self.vault.profile_drafts.pop(args["draft_id"], None)
            return {"saved": True, "field_count": len(fields), "field_keys": sorted(new_keys)}

    def reveal_field(self, client: str, capability: str, args: dict[str, str], operation_id: str | None = None) -> dict[str, Any]:
        """Reveal one sensitive profile field in the HUD after exact T2 approval."""
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            if args.get("lease_id") != lease["id"]:
                raise VaultError("Vault lease changed; request approval again")
            field_key = args.get("field_key", "")
            with self.vault.store.connect() as connection:
                exists = connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_profile_fields'").fetchone()
                if not exists:
                    raise VaultError("Profile field unavailable")
                row = connection.execute(
                    "SELECT field_key, section, updated_at, nonce, cipher FROM private_profile_fields WHERE field_key=?",
                    (field_key,),
                ).fetchone()
            if not row:
                raise VaultError("Profile field unavailable")
            record_hash = fingerprint({"field_key": row["field_key"], "updated_at": row["updated_at"], "cipher": row["cipher"].hex()})
            if record_hash != args.get("record_hash"):
                raise VaultError("Profile field changed; refresh and request approval again")
            if not operation_id:
                return {
                    "field_key": field_key,
                    "destination": "This private Vault HUD only",
                    "display_seconds": 10,
                    "description": "Reveal this single encrypted sensitive profile field in this HUD for 10 seconds.",
                }
            record = self._decrypt_row(lease, row)
            self.vault.active(client, capability)
            return {"field_key": field_key, "value": record["value"], "display_seconds": 10}

    def delete_field(self, client: str, capability: str, args: dict[str, str], operation_id: str | None = None) -> dict[str, Any]:
        """Securely delete one profile field after exact T4 approval."""
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            if args.get("lease_id") != lease["id"]:
                raise VaultError("Vault lease changed; request approval again")
            field_key = args.get("field_key", "")
            with self.vault.store.connect() as connection:
                exists = connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_profile_fields'").fetchone()
                if not exists:
                    raise VaultError("Profile field unavailable")
                row = connection.execute(
                    "SELECT field_key, section, updated_at, nonce, cipher FROM private_profile_fields WHERE field_key=?",
                    (field_key,),
                ).fetchone()
                if not row:
                    raise VaultError("Profile field unavailable")
                record_hash = fingerprint({"field_key": row["field_key"], "updated_at": row["updated_at"], "cipher": row["cipher"].hex()})
                if record_hash != args.get("record_hash"):
                    raise VaultError("Profile field changed; refresh and request approval again")
                if not operation_id:
                    return {
                        "field_key": field_key,
                        "record_hash": record_hash,
                        "description": "T4 secure deletion: permanently erase this encrypted profile field from the Personal Vault under SQLite secure_delete=ON. No plaintext value is retained.",
                    }
                connection.execute("BEGIN IMMEDIATE")
                deleted = connection.execute("DELETE FROM private_profile_fields WHERE field_key=?", (field_key,)).rowcount
                if deleted != 1:
                    raise VaultError("Profile field deletion failed")
                now = datetime.now(UTC).isoformat()
                event_id = uuid.uuid4().hex
                audit_payload = json.dumps({"action": "secure_delete", "field_key": field_key, "operation_id": operation_id}, sort_keys=True).encode()
                a_nonce = secrets.token_bytes(12)
                a_cipher = AESGCM(bytes(lease["key"])).encrypt(a_nonce, audit_payload, self._audit_aad(lease["identity"], event_id, now))
                connection.execute("INSERT INTO private_profile_audit VALUES(?,?,?,?,?)", (event_id, operation_id, now, a_nonce, a_cipher))
                self.vault.active(client, capability)
            return {"deleted": True, "field_key": field_key}

    def audit_history(self, client: str, capability: str) -> list[dict[str, Any]]:
        """Return decrypted metadata-only profile audit history (no deleted or raw field values)."""
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            with self.vault.store.connect() as connection:
                exists = connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_profile_audit'").fetchone()
                if not exists:
                    return []
                rows = connection.execute("SELECT id, operation_id, created, nonce, cipher FROM private_profile_audit ORDER BY created DESC LIMIT 100").fetchall()
            events: list[dict[str, Any]] = []
            for row in rows:
                try:
                    data = json.loads(AESGCM(bytes(lease["key"])).decrypt(row["nonce"], row["cipher"], self._audit_aad(lease["identity"], row["id"], row["created"])))
                    events.append({"id": row["id"], "created": row["created"], **data})
                except Exception as exc:
                    raise VaultError("Profile audit integrity verification failed") from exc
            self.vault.active(client, capability)
            return events
