"""Timed HUD-only leases and ciphertext drafts. No tool/model plaintext interface."""

import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
import uuid
from typing import Any

from backend.core.config import get_settings
from backend.security import private_mode
from backend.vault.crypto import VaultError
from backend.vault.store import VaultStore, fingerprint


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class VaultService:
    def __init__(self, store: VaultStore | None = None) -> None:
        self.store = store or VaultStore()
        self.lease: dict[str, Any] | None = None
        self.drafts: dict[str, dict[str, Any]] = {}
        self.displays: dict[str, str] = {}
        self.timer: threading.Timer | None = None
        self.restored = False

    def restore_displays(self) -> None:
        with private_mode.mutex:
            if self.restored:
                return
            try:
                self.displays = self.store.display_claims()
                private_mode.clients.update(self.displays)
                self.restored = True
            except (VaultError, OSError):
                # Fail closed on damaged display metadata; never silently release capture.
                private_mode.storage_unavailable = True
                raise

    def display_state(self) -> str:
        return fingerprint(self.displays)

    def revoke(self) -> None:
        with private_mode.mutex:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.lease:
                key = self.lease["key"]
                key[:] = b"\0" * len(key)
            self.lease = None
            self.drafts.clear()
            # Do not unshield a paused/crashed browser which may still display a value.

    def expire(self, lease_id: str) -> None:
        with private_mode.mutex:
            if self.lease and self.lease["id"] == lease_id:
                self.revoke()

    def status(self) -> dict[str, Any]:
        with private_mode.mutex:
            if self.lease and (get_settings().security.kill_switch_active or time.monotonic() >= self.lease["deadline"]):
                self.revoke()
            if sys.platform != "win32":
                return {"available": False, "reason": "Windows DPAPI unavailable"}
            try:
                self.restore_displays()
                state = self.store.state()
                return {"available": True, "state": state, "initialized": state != "uninitialized",
                        "unlocked": bool(self.lease), "display_shield": private_mode.protected(),
                        "display_count": len(self.displays), "display_state": self.display_state()}
            except (VaultError, OSError):
                return {"available": False, "reason": "Vault storage unavailable; existing files preserved"}

    def active(self, client: str, capability: str) -> dict[str, Any]:
        self.status()
        lease = self.lease
        if get_settings().security.kill_switch_active or not lease or lease["client"] != client or not hmac.compare_digest(lease["digest"], digest(capability)):
            raise VaultError("Vault locked or access expired")
        return lease

    def unlock(self, client: str, expected: str) -> dict[str, Any]:
        with private_mode.mutex:
            self.restore_displays()
            if get_settings().security.kill_switch_active:
                raise VaultError("Emergency stop active")
            if private_mode.active_browser_operations:
                raise VaultError("Wait for browser operations to finish before unlocking")
            if client in self.displays:
                raise VaultError("Clear the existing private display before unlocking again")
            identity, key = self.store.open(expected)
            self.revoke()
            capability = secrets.token_urlsafe(32)
            lease_id = uuid.uuid4().hex
            try:
                self.store.claim_display(client, digest(capability))
            except Exception:
                key[:] = b"\0" * len(key)
                raise
            self.lease = {"client": client, "id": lease_id, "identity": identity, "key": key,
                          "digest": digest(capability), "deadline": time.monotonic() + 120}
            self.displays[client] = digest(capability)
            private_mode.clients.add(client)
            self.timer = threading.Timer(120, self.expire, args=(lease_id,))
            self.timer.daemon = True
            self.timer.start()
            return {"capability": capability, "lease_id": lease_id, "expires_in": 120}

    def lock(self, client: str, capability: str) -> None:
        with private_mode.mutex:
            self.restore_displays()
            known = self.displays.get(client)
            if not known or not hmac.compare_digest(known, digest(capability)):
                raise VaultError("Private display acknowledgement rejected")
            if self.lease and self.lease["client"] == client:
                self.revoke()
            self.store.clear_display(client, known)
            del self.displays[client]
            private_mode.clients.discard(client)

    def reset_displays(self, expected: str, approval_id: str | None = None) -> dict[str, Any]:
        with private_mode.mutex:
            self.restore_displays()
            if get_settings().security.kill_switch_active or self.lease or expected != self.display_state() or not self.displays:
                raise VaultError("Lock active sessions first, then request a fresh display recovery preview")
            result = {"display_count": len(self.displays), "clients": sorted(self.displays)}
            if approval_id:
                self.store.reset_displays(self.displays, approval_id)
                private_mode.clients.difference_update(self.displays)
                self.displays.clear()
                result["cleared"] = True
            return result

    def catalog(self, client: str, capability: str) -> list[dict[str, Any]]:
        with private_mode.mutex:
            lease = self.active(client, capability)
            result = [{**self.store.metadata(row), **json.loads(self.store.decrypt(lease["identity"], lease["key"], row, "title"))} for row in self.store.rows()]
            self.active(client, capability)
            return result

    def stage(self, client: str, capability: str, label: str, kind: str, value: str) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.active(client, capability)
            if len(self.drafts) >= 10:
                raise VaultError("Draft capacity reached; lock to discard drafts")
            row = self.store.encrypt(lease["identity"], lease["key"], label, kind, value)
            operation = uuid.uuid4().hex
            self.drafts[operation] = {"row": row, "lease_id": lease["id"]}
            return {"draft_id": operation, "record_hash": self.store.metadata(row)["record_hash"], "entry_id": row["id"], "lease_id": lease["id"]}

    def draft(self, client: str, capability: str, arguments: dict[str, Any], commit: bool = False) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.active(client, capability)
            draft = self.drafts.get(arguments["draft_id"])
            if not draft or draft["lease_id"] != lease["id"] or arguments["lease_id"] != lease["id"] or arguments["record_hash"] != self.store.metadata(draft["row"])["record_hash"]:
                raise VaultError("Draft unavailable or changed; stage the entry again")
            if commit:
                return self.store.commit(arguments["draft_id"], draft["row"])
            return {"entry_id": draft["row"]["id"], "storage": "Encrypted local AppData vault", "snapshot": "Create only; no previous entry is overwritten"}

    def entry(self, client: str, capability: str, arguments: dict[str, Any], reveal: bool = False) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.active(client, capability)
            if arguments["lease_id"] != lease["id"]:
                raise VaultError("Vault lease changed; request approval again")
            row = next((row for row in self.store.rows() if row["id"] == arguments["entry_id"]), None)
            if not row or self.store.metadata(row)["record_hash"] != arguments["record_hash"]:
                raise VaultError("Entry unavailable or changed")
            if not reveal:
                return {"entry_id": row["id"], "destination": "This private Vault HUD only", "display_seconds": 10}
            value = self.store.decrypt(lease["identity"], lease["key"], row, "value")
            self.active(client, capability)
            return {"entry_id": row["id"], "value": value, "display_seconds": 10}


vault = VaultService()
