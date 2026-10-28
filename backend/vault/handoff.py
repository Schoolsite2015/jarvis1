"""One-use, selected-version delivery to the inert form in the private HUD only."""

import json
import secrets
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.security import private_mode
from backend.vault.crypto import VaultError
from backend.vault.history import VaultHistory
from backend.vault.store import fingerprint

if TYPE_CHECKING:
    from backend.vault.service import VaultService

SLOTS = {"identity": "Identity", "contact": "Contact", "note": "Note"}
DESTINATION = "Inert form in this private Vault HUD only"
MAX_RECEIPTS = 500


class VaultHandoff:
    def __init__(self, service: "VaultService") -> None:
        self.service = service

    def current(self, lease: dict[str, Any], mappings: list[dict[str, str]]) -> list[dict[str, Any]]:
        rows = []
        history = VaultHistory(self.service.store)
        for mapping in mappings:
            chain = history.locate(mapping["entry_id"], lease["identity"], lease["key"])
            row = chain[-1]
            if row["id"] != mapping["entry_id"] or self.service.store.metadata(row)["record_hash"] != mapping["record_hash"]:
                raise VaultError("Handoff source changed; select the current version again")
            self.service.entry_state(lease, chain[0]["id"], {"lifecycle_hash": mapping["lifecycle_hash"]})
            title = json.loads(self.service.store.decrypt(lease["identity"], lease["key"], row, "title"))
            if title["kind"] != mapping["slot"]:
                raise VaultError("Select a matching noncredential entry kind for each fixed field")
            rows.append(row)
        return rows

    def prepare(self, client: str, capability: str, lease_id: str, mappings: Any) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.service.active(client, capability)
            if lease_id != lease["id"] or len(self.service.handoffs) >= 10:
                raise VaultError("Handoff session changed or plan capacity reached; lock to clear")
            if not isinstance(mappings, list) or not 1 <= len(mappings) <= 3:
                raise VaultError("Select one to three private fields")
            keys = {"slot", "entry_id", "record_hash", "lifecycle_hash"}
            for mapping in mappings:
                if (not isinstance(mapping, dict) or set(mapping) != keys
                        or any(not isinstance(value, str) or not 1 <= len(value) <= 128 for value in mapping.values())
                        or mapping["slot"] not in SLOTS):
                    raise VaultError("Invalid private field selection")
            if len({m["slot"] for m in mappings}) != len(mappings) or len({m["entry_id"] for m in mappings}) != len(mappings):
                raise VaultError("Each source and destination must be selected once")
            mappings = sorted((dict(mapping) for mapping in mappings), key=lambda mapping: mapping["slot"])
            self.current(lease, mappings)  # Metadata only; never decrypt values for preview.
            plan = {"plan_id": uuid.uuid4().hex, "lease_id": lease_id, "client_id": client,
                    "destination": DESTINATION, "mappings": mappings, "display_seconds": 10,
                    "snapshot": {mapping["slot"]: "" for mapping in mappings}}
            plan_hash = fingerprint(plan)
            self.service.handoffs[plan["plan_id"]] = {"plan": plan, "plan_hash": plan_hash, "used": False}
            return {"plan_id": plan["plan_id"], "plan_hash": plan_hash, "lease_id": lease_id}

    def deliver(self, client: str, capability: str, arguments: dict[str, str], operation: str | None = None) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.service.active(client, capability)
            draft = self.service.handoffs.get(arguments["plan_id"])
            if (not draft or draft["used"] or arguments["plan_hash"] != draft["plan_hash"]
                    or arguments["lease_id"] != lease["id"] or draft["plan"]["lease_id"] != lease["id"]):
                raise VaultError("Handoff unavailable, consumed or changed; prepare a fresh selection")
            plan = draft["plan"]
            rows = self.current(lease, plan["mappings"])
            if not operation:
                return {"destination": DESTINATION, "mappings": plan["mappings"], "display_seconds": 10,
                        "description": "T2: deliver only these exact current encrypted versions to matching blank text fields in this private HUD for 10 seconds. Credential entries and password fields are refused. An encrypted blank-field snapshot is saved first. No external form, browser tab, network destination or submission is authorized. Delivery is one-use; lost responses cannot be replayed."}
            store = self.service.store
            with store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("CREATE TABLE IF NOT EXISTS private_handoffs(operation_id TEXT PRIMARY KEY, plan_id TEXT UNIQUE NOT NULL, created TEXT NOT NULL, nonce BLOB NOT NULL, cipher BLOB NOT NULL)")
                if connection.execute("SELECT COUNT(*) FROM private_handoffs").fetchone()[0] >= MAX_RECEIPTS:
                    raise VaultError("Private handoff receipt capacity reached; existing evidence preserved")
                if connection.execute("SELECT 1 FROM private_handoffs WHERE plan_id=? OR operation_id=?", (plan["plan_id"], operation)).fetchone():
                    raise VaultError("Private handoff was already claimed; delivery cannot be replayed")
                created = datetime.now(UTC).isoformat()
                nonce = secrets.token_bytes(12)
                aad = json.dumps(["jarvis-private-handoff-1", lease["identity"], operation, plan["plan_id"], created]).encode()
                cipher = AESGCM(bytes(lease["key"])).encrypt(nonce, json.dumps({"plan": plan, "plan_hash": draft["plan_hash"], "status": "claimed_before_delivery"}, sort_keys=True).encode(), aad)
                connection.execute("INSERT INTO private_handoffs VALUES(?,?,?,?,?)", (operation, plan["plan_id"], created, nonce, cipher))
                stored = connection.execute("SELECT nonce,cipher FROM private_handoffs WHERE operation_id=?", (operation,)).fetchone()
                if not stored or stored["nonce"] != nonce or stored["cipher"] != cipher:
                    raise VaultError("Private handoff snapshot verification failed")
                self.service.active(client, capability)
            # Durable claim/snapshot precedes any plaintext delivery, including failures.
            draft["used"] = True
            self.current(lease, plan["mappings"])
            fields = []
            for mapping, row in zip(plan["mappings"], rows, strict=True):
                value = store.decrypt(lease["identity"], lease["key"], row, "value")
                if not 1 <= len(value) <= 250 or any(ord(char) < 32 for char in value):
                    raise VaultError("Private sandbox supports single-line values of 1–250 characters only")
                fields.append({"slot": mapping["slot"], "value": value})
            self.service.active(client, capability)
            return {"operation_id": operation, "status": "released_to_hud", "fields": fields, "display_seconds": 10}
