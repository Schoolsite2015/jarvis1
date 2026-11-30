"""Encrypted Personal Vault profile, document metadata, and local extraction tests (synthetic fixtures only)."""

import base64
import io
import json
import uuid
from pathlib import Path

import pytest
from PIL import Image

from backend.documents.structured_extract import extract_structured_candidates
from backend.tests.test_personal_center import client as client
from backend.tests.test_personal_center import personal_db as personal_db
from backend.tests.test_vault import approved, unlock
from backend.tests.test_vault import vault_env as vault_env

NEW_VAULT_ROUTES = [
    ("POST", "/vault/renew"),
    ("GET", "/vault/profile/schema"),
    ("GET", "/vault/profile"),
    ("POST", "/vault/profile/stage"),
    ("POST", "/vault/profile/commit"),
    ("POST", "/vault/profile/reveal"),
    ("POST", "/vault/profile/delete"),
    ("GET", "/vault/profile/audit"),
    ("POST", "/vault/documents/metadata"),
    ("POST", "/vault/documents/delete"),
]


@pytest.mark.parametrize("method,path", NEW_VAULT_ROUTES)
def test_new_vault_routes_require_auth_and_matrix(client, method, path):
    matrix = (Path(__file__).resolve().parents[2] / "docs/API_AUTH_MATRIX.md").read_text(encoding="utf-8")
    assert f"{method} {path}" in matrix
    client.headers.pop("Authorization")
    assert client.request(method, path, json={} if method == "POST" else None).status_code == 401


def test_profile_schema_has_five_sections_and_no_user_data(client):
    resp = client.get("/vault/profile/schema")
    assert resp.status_code == 200
    data = resp.json()
    assert data["sections"] == ["personal", "family", "education", "identity", "additional"]
    assert "education.class10.percentage" in [f["key"] for f in data["fields"]]
    assert "education.class12.roll_number" in [f["key"] for f in data["fields"]]


def test_encrypted_profile_intake_masking_reveal_discrepancy_and_secure_delete(client, vault_env, personal_db):
    cred, _ = unlock(client)
    aadhaar_synth = "9876 5432 1098"
    legal_marker = "SYNTHETIC APPLICANT " + uuid.uuid4().hex[:6]
    discrepancy_alt = "Alternate Locality, District B 999888"

    batch = [
        {"field_key": "personal.legal_name", "value": legal_marker, "source": "synthetic_doc", "verification_status": "verified"},
        {"field_key": "personal.preferred_name", "value": "Sunny", "source": "manual_intake", "verification_status": "verified"},
        {"field_key": "identity.aadhaar_number", "value": aadhaar_synth, "source": "aadhaar_intake", "verification_status": "verified"},
        {"field_key": "education.class10.obtained_marks", "value": "400", "source": "marksheet", "verification_status": "verified"},
        {"field_key": "education.class10.total_marks", "value": "500", "source": "marksheet", "verification_status": "verified"},
        {"field_key": "education.class10.percentage", "value": "80.0%", "source": "marksheet", "verification_status": "verified"},
        {
            "field_key": "education.class12.school_locality",
            "value": "Primary Locality, District A",
            "source": "record_doc",
            "verification_status": "verified",
            "discrepancy": {"alternate_value": discrepancy_alt, "alternate_source": "user_note", "note": "District differs between user note and record"},
        },
    ]
    stage = client.post("/vault/profile/stage", json={"fields": json.dumps(batch)})
    assert stage.status_code == 200, stage.text
    draft = stage.json()
    commit_resp, used = approved(client, "/vault/profile/commit", {"draft_id": draft["draft_id"], "draft_hash": draft["draft_hash"], "lease_id": cred["lease_id"]})
    assert commit_resp.status_code == 200 and commit_resp.json()["saved"]
    assert client.post("/vault/profile/commit", json=used).status_code == 409

    # Sensitive values masked in /vault/profile, absent from DB raw bytes
    listed = client.get("/vault/profile").json()["fields"]
    aadhaar_entry = next(f for f in listed if f["field_key"] == "identity.aadhaar_number")
    assert aadhaar_entry["masked_value"] == "XXXX-XXXX-1098"
    assert "value" not in aadhaar_entry
    assert aadhaar_entry["auto_reuse"] is False and aadhaar_entry["requires_confirmation"] is True

    c12_loc = next(f for f in listed if f["field_key"] == "education.class12.school_locality")
    assert c12_loc["verification_status"] == "conflicted"
    assert c12_loc["auto_reuse"] is False and c12_loc["requires_confirmation"] is True

    for path in (vault_env.store.path, personal_db.db_path):
        raw_bytes = path.read_bytes()
        assert aadhaar_synth.encode() not in raw_bytes
        assert legal_marker.encode() not in raw_bytes

    # Reveal sensitive entry requires exact T2 approval
    rev_resp, _ = approved(client, "/vault/profile/reveal", {"field_key": "identity.aadhaar_number", "record_hash": aadhaar_entry["record_hash"], "lease_id": cred["lease_id"]})
    assert rev_resp.status_code == 200
    assert rev_resp.json()["value"] == aadhaar_synth

    # Delete requires T4 approval
    del_preview = client.post("/vault/profile/delete", json={"field_key": "personal.preferred_name", "record_hash": next(f for f in listed if f["field_key"] == "personal.preferred_name")["record_hash"], "lease_id": cred["lease_id"]})
    assert del_preview.status_code == 200 and del_preview.json()["requires_confirmation"]
    pref_hash = next(f for f in listed if f["field_key"] == "personal.preferred_name")["record_hash"]
    assert client.post(f"/approvals/{del_preview.json()['approval_id']}/decision", json={"decision": "approve"}).status_code == 200
    del_done = client.post("/vault/profile/delete", json={"field_key": "personal.preferred_name", "record_hash": pref_hash, "lease_id": cred["lease_id"], "approval_id": del_preview.json()["approval_id"]})
    assert del_done.status_code == 200 and del_done.json()["deleted"]
    assert all(f["field_key"] != "personal.preferred_name" for f in client.get("/vault/profile").json()["fields"])

    # Audit log tracks operations without exposing deleted value
    audit = client.get("/vault/profile/audit").json()["events"]
    assert any(ev["action"] == "secure_delete" for ev in audit)
    assert "Sunny" not in json.dumps(audit)


def test_profile_validation_rejects_bad_ids_math_and_health(client, vault_env):
    cred, _ = unlock(client)
    assert client.post("/vault/profile/stage", json={"fields": json.dumps([{"field_key": "identity.aadhaar_number", "value": "1234"}])}).status_code == 409
    assert client.post("/vault/profile/stage", json={"fields": json.dumps([{"field_key": "additional.health_condition", "value": "None"}])}).status_code == 409
    bad_math = [
        {"field_key": "education.class10.obtained_marks", "value": "400"},
        {"field_key": "education.class10.total_marks", "value": "500"},
        {"field_key": "education.class10.percentage", "value": "95.0%"},
    ]
    assert client.post("/vault/profile/stage", json={"fields": json.dumps(bad_math)}).status_code == 409
    renew_resp, _ = approved(client, "/vault/renew", {"lease_id": cred["lease_id"]})
    assert renew_resp.status_code == 200 and renew_resp.json()["expires_in"] == 120


def test_typed_document_metadata_image_dimensions_and_delete(client, vault_env):
    cred, _ = unlock(client)
    buf = io.BytesIO()
    Image.new("RGB", (200, 240), color=(255, 255, 255)).save(buf, format="PNG")
    stage = client.post("/vault/live/documents/stage", json={"name": "photo.png", "bytes": base64.b64encode(buf.getvalue()).decode(), "doc_type": "photograph"})
    assert stage.status_code == 200
    doc_id = stage.json()["document_id"]
    res, _ = approved(client, "/vault/live/documents/commit", stage.json())
    assert res.status_code == 200
    listed = client.post("/vault/live/documents/list", json={}).json()
    assert listed["documents"] == [{"document_id": doc_id, "name": "photo.png"}]
    meta = listed["metadata"][0]
    assert meta["doc_type"] == "photograph" and meta["image_width"] == 200 and meta["image_height"] == 240

    upd, _ = approved(client, "/vault/documents/metadata", {"document_id": doc_id, "doc_type": "signature", "lease_id": cred["lease_id"], "verification_status": "verified"})
    assert upd.status_code == 200 and upd.json()["metadata"]["doc_type"] == "signature"

    del_resp, _ = approved(client, "/vault/documents/delete", {"document_id": doc_id, "sha256": meta["sha256"], "lease_id": cred["lease_id"]})
    assert del_resp.status_code == 200 and del_resp.json()["deleted"]
    assert client.post("/vault/live/documents/list", json={}).json()["documents"] == []


def test_structured_extraction_separates_class10_class12_and_never_guesses_masked_ids():
    sample_text = (
        "Candidate Name: TEST STUDENT ONE\n"
        "Father's Name: TEST FATHER ONE\n"
        "Aadhaar Number: XXXX XXXX 4321\n"
        "APAAR ID: 123456789012\n"
        "Class 10 Details\n"
        "Board: CBSE\n"
        "Passing Year: 2024\n"
        "Percentage: 88.5%\n"
        "Class 12 Details\n"
        "Board: CBSE\n"
        "Pass Status: Appearing\n"
        "Roll Number: R/99/12345\n"
    )
    out = extract_structured_candidates([{"text": sample_text, "location": "Page 1"}])
    by_key = {item["field_key"]: item for item in out["profile_candidates"]}
    assert by_key["personal.legal_name"]["value"] == "TEST STUDENT ONE"
    assert "identity.aadhaar_number" not in by_key  # Masked ID must not be guessed
    assert by_key["identity.apaar_id"]["masked_value"] == "XXXX-XXXX-9012"
    assert by_key["education.class10.passing_year"]["value"] == "2024"
    assert by_key["education.class10.percentage"]["value"] == "88.5%"
    assert by_key["education.class12.pass_status"]["value"] == "Appearing"
    assert by_key["education.class12.roll_number"]["value"] == "R/99/12345"
