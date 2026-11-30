"""Private document bytes and encrypted metadata in the existing vault."""

import asyncio
import base64
import contextlib
import hashlib
import io
import json
import mimetypes
import re
import secrets
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psutil
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.security import private_mode
from backend.vault.crypto import VaultError
from backend.vault.service import VaultService

MAX_UPLOAD = 10 * 1024 * 1024
SUFFIXES = {".txt", ".pdf", ".docx", ".png", ".jpg", ".jpeg"}
DOCUMENT_TYPES = {
    "class10_marksheet",
    "class12_marksheet",
    "aadhaar",
    "apaar",
    "digilocker",
    "passport",
    "birth_certificate",
    "school_id",
    "photograph",
    "signature",
    "application_record",
    "certificate",
    "other",
}


def _image_dimensions(name: str, data: bytes) -> tuple[int, int] | tuple[None, None]:
    if Path(name).suffix.lower() not in {".png", ".jpg", ".jpeg"}:
        return None, None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            return int(image.width), int(image.height)
    except Exception:
        return None, None


class PrivateDocuments:
    def __init__(self, vault: VaultService) -> None:
        self.vault = vault

    @staticmethod
    def _meta_aad(identity: str, identifier: str) -> bytes:
        return json.dumps(["jarvis-private-docmeta-1", identity, identifier]).encode()

    def _encrypt_meta(self, lease: dict[str, Any], identifier: str, meta: dict[str, Any]) -> tuple[bytes, bytes]:
        nonce = secrets.token_bytes(12)
        cipher = AESGCM(bytes(lease["key"])).encrypt(
            nonce, json.dumps(meta, sort_keys=True).encode(), self._meta_aad(lease["identity"], identifier)
        )
        return nonce, cipher

    def _decrypt_meta(self, lease: dict[str, Any], identifier: str, row: Any) -> dict[str, Any]:
        try:
            data = json.loads(
                AESGCM(bytes(lease["key"])).decrypt(row["nonce"], row["cipher"], self._meta_aad(lease["identity"], identifier))
            )
            if not isinstance(data, dict):
                raise ValueError
            return data
        except Exception as exc:
            raise VaultError("Private document metadata verification failed") from exc

    def stage(
        self,
        client: str,
        capability: str,
        name: str,
        data: bytes,
        doc_type: str = "other",
        source_label: str = "manual_upload",
    ) -> dict[str, str]:
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            if len(self.vault.document_drafts) >= 5:
                raise VaultError("Document draft limit reached; lock to clear")
            clean_type = (doc_type or "other").strip().lower()
            if clean_type not in DOCUMENT_TYPES:
                raise VaultError("Choose a supported document category")
            if not re.fullmatch(r"[^/\\:\x00-\x1f]{1,120}", name) or Path(name).suffix.lower() not in SUFFIXES or not 1 <= len(data) <= MAX_UPLOAD:
                raise VaultError("Choose TXT, PDF, DOCX, PNG or JPEG up to 10 MiB")
            identifier = uuid.uuid4().hex
            sha256 = hashlib.sha256(data).hexdigest()
            width, height = _image_dimensions(name, data)
            mime_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
            now = datetime.now(UTC).isoformat()
            payload = {"name": name, "sha256": sha256, "bytes": base64.b64encode(data).decode()}
            meta = {
                "document_id": identifier,
                "name": name,
                "doc_type": clean_type,
                "source_label": (source_label or "manual_upload").strip()[:120],
                "verification_status": "verified" if clean_type in {"photograph", "signature"} else "extracted_unconfirmed",
                "mime_type": mime_type,
                "size_bytes": len(data),
                "sha256": sha256,
                "image_width": width,
                "image_height": height,
                "created_at": now,
                "updated_at": now,
            }
            nonce = secrets.token_bytes(12)
            aad = json.dumps(["jarvis-private-document-1", lease["identity"], identifier]).encode()
            cipher = AESGCM(bytes(lease["key"])).encrypt(nonce, json.dumps(payload).encode(), aad)
            meta_nonce, meta_cipher = self._encrypt_meta(lease, identifier, meta)
            self.vault.active(client, capability)
            self.vault.document_drafts[identifier] = {
                "lease_id": lease["id"],
                "nonce": nonce,
                "cipher": cipher,
                "meta_nonce": meta_nonce,
                "meta_cipher": meta_cipher,
                "doc_type": clean_type,
            }
            return {"document_id": identifier, "document_hash": hashlib.sha256(nonce + cipher).hexdigest(), "lease_id": lease["id"]}

    def draft(self, client: str, capability: str, args: dict[str, str], operation: str | None = None) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            draft = self.vault.document_drafts.get(args["document_id"])
            if not draft or draft["lease_id"] != lease["id"] or args["lease_id"] != lease["id"] or hashlib.sha256(draft["nonce"] + draft["cipher"]).hexdigest() != args["document_hash"]:
                raise VaultError("Private document draft changed or expired")
            if not operation:
                return {
                    "description": "Save this explicitly selected document encrypted in the existing private vault. No website upload or ordinary indexing is authorized.",
                    "document_id": args["document_id"],
                    "doc_type": draft.get("doc_type", "other"),
                }
            with self.vault.store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("CREATE TABLE IF NOT EXISTS private_documents(id TEXT PRIMARY KEY, operation_id TEXT UNIQUE, nonce BLOB NOT NULL, cipher BLOB NOT NULL)")
                connection.execute("CREATE TABLE IF NOT EXISTS private_document_meta(document_id TEXT PRIMARY KEY, nonce BLOB NOT NULL, cipher BLOB NOT NULL)")
                if connection.execute("SELECT COUNT(*) FROM private_documents").fetchone()[0] >= 50:
                    raise VaultError("Private document capacity reached")
                connection.execute("INSERT INTO private_documents VALUES(?,?,?,?)", (args["document_id"], operation, draft["nonce"], draft["cipher"]))
                if "meta_nonce" in draft and "meta_cipher" in draft:
                    connection.execute(
                        "INSERT INTO private_document_meta VALUES(?,?,?)",
                        (args["document_id"], draft["meta_nonce"], draft["meta_cipher"]),
                    )
                row = connection.execute("SELECT nonce,cipher FROM private_documents WHERE id=?", (args["document_id"],)).fetchone()
                if not row or bytes(row["cipher"]) != draft["cipher"]:
                    raise VaultError("Private document write verification failed")
                self.vault.active(client, capability)
            self.vault.document_drafts.pop(args["document_id"])
            return {"document_id": args["document_id"], "saved": True, "doc_type": draft.get("doc_type", "other")}

    def read(self, client: str, capability: str, identifier: str) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            with self.vault.store.connect() as connection:
                row = connection.execute("SELECT nonce,cipher FROM private_documents WHERE id=?", (identifier,)).fetchone()
            if not row:
                raise VaultError("Private document unavailable")
            try:
                aad = json.dumps(["jarvis-private-document-1", lease["identity"], identifier]).encode()
                payload = json.loads(AESGCM(bytes(lease["key"])).decrypt(row["nonce"], row["cipher"], aad))
                raw = base64.b64decode(payload.pop("bytes"), validate=True)
                if hashlib.sha256(raw).hexdigest() != payload["sha256"]:
                    raise ValueError
                return {**payload, "data": raw, "document_id": identifier}
            except Exception as exc:
                raise VaultError("Private document integrity verification failed") from exc

    def read_metadata(self, client: str, capability: str, identifier: str) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            with self.vault.store.connect() as connection:
                has_meta = connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_document_meta'").fetchone()
                meta_row = (
                    connection.execute("SELECT nonce, cipher FROM private_document_meta WHERE document_id=?", (identifier,)).fetchone()
                    if has_meta
                    else None
                )
            if meta_row:
                return self._decrypt_meta(lease, identifier, meta_row)
            doc = self.read(client, capability, identifier)
            width, height = _image_dimensions(doc["name"], doc["data"])
            return {
                "document_id": identifier,
                "name": doc["name"],
                "doc_type": "other",
                "source_label": "manual_upload",
                "verification_status": "extracted_unconfirmed",
                "mime_type": mimetypes.guess_type(doc["name"])[0] or "application/octet-stream",
                "size_bytes": len(doc["data"]),
                "sha256": doc["sha256"],
                "image_width": width,
                "image_height": height,
                "created_at": "",
                "updated_at": "",
            }

    def update_metadata(
        self,
        client: str,
        capability: str,
        identifier: str,
        doc_type: str,
        source_label: str = "",
        verification_status: str = "verified",
    ) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            clean_type = (doc_type or "other").strip().lower()
            if clean_type not in DOCUMENT_TYPES:
                raise VaultError("Choose a supported document category")
            if verification_status not in {"unverified", "extracted_unconfirmed", "verified", "conflicted"}:
                raise VaultError("Invalid document verification status")
            meta = self.read_metadata(client, capability, identifier)
            now = datetime.now(UTC).isoformat()
            meta.update(
                doc_type=clean_type,
                source_label=(source_label or meta.get("source_label") or "manual_upload").strip()[:120],
                verification_status=verification_status,
                updated_at=now,
            )
            nonce, cipher = self._encrypt_meta(lease, identifier, meta)
            with self.vault.store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("CREATE TABLE IF NOT EXISTS private_document_meta(document_id TEXT PRIMARY KEY, nonce BLOB NOT NULL, cipher BLOB NOT NULL)")
                connection.execute(
                    "INSERT INTO private_document_meta(document_id, nonce, cipher) VALUES(?,?,?) "
                    "ON CONFLICT(document_id) DO UPDATE SET nonce=excluded.nonce, cipher=excluded.cipher",
                    (identifier, nonce, cipher),
                )
                self.vault.active(client, capability)
            return meta

    def delete(self, client: str, capability: str, args: dict[str, str], operation_id: str | None = None) -> dict[str, Any]:
        """Securely delete a stored private document after exact T4 confirmation."""
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            if args.get("lease_id") != lease["id"]:
                raise VaultError("Vault lease changed; refresh and request approval again")
            identifier = args.get("document_id", "")
            meta = self.read_metadata(client, capability, identifier)
            if args.get("sha256") and args["sha256"] != meta["sha256"]:
                raise VaultError("Document hash mismatch; refresh and request approval again")
            if not operation_id:
                return {
                    "document_id": identifier,
                    "doc_type": meta["doc_type"],
                    "sha256": meta["sha256"],
                    "description": "T4 secure deletion: permanently erase this encrypted document and its metadata from the Private Vault under SQLite secure_delete=ON.",
                }
            with self.vault.store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                deleted = connection.execute("DELETE FROM private_documents WHERE id=?", (identifier,)).rowcount
                if deleted != 1:
                    raise VaultError("Private document unavailable")
                if connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_document_meta'").fetchone():
                    connection.execute("DELETE FROM private_document_meta WHERE document_id=?", (identifier,))
                self.vault.active(client, capability)
            return {"deleted": True, "document_id": identifier}

    def catalog(self, client: str, capability: str) -> list[dict[str, str]]:
        with private_mode.mutex:
            self.vault.active(client, capability)
            with self.vault.store.connect() as connection:
                if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_documents'").fetchone():
                    return []
                identifiers = [row[0] for row in connection.execute("SELECT id FROM private_documents LIMIT 50")]
            return [{"document_id": identifier, "name": self.read(client, capability, identifier)["name"]} for identifier in identifiers]

    def catalog_detailed(self, client: str, capability: str) -> list[dict[str, Any]]:
        with private_mode.mutex:
            self.vault.active(client, capability)
            with self.vault.store.connect() as connection:
                if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_documents'").fetchone():
                    return []
                identifiers = [row[0] for row in connection.execute("SELECT id FROM private_documents LIMIT 50")]
            return [self.read_metadata(client, capability, identifier) for identifier in identifiers]

    async def extract(self, client: str, capability: str, identifier: str) -> dict[str, Any]:
        document = self.read(client, capability, identifier)
        meta = self.read_metadata(client, capability, identifier)
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "backend.documents.private_worker",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=str(Path(__file__).resolve().parents[2]),
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        header = json.dumps({"suffix": Path(document["name"]).suffix.lower(), "doc_type": meta.get("doc_type", "other")}).encode() + b"\n"
        task = asyncio.create_task(process.communicate(header + document["data"]))
        try:
            for _ in range(400):
                self.vault.active(client, capability)
                with contextlib.suppress(psutil.NoSuchProcess):
                    worker = psutil.Process(process.pid)
                    if sum(p.memory_info().rss for p in [worker, *worker.children(recursive=True)]) > 512 * 1024 * 1024:
                        raise VaultError("Private parser memory limit exceeded")
                if task.done():
                    break
                await asyncio.sleep(0.05)
            else:
                raise VaultError("Private document extraction exceeded 20 seconds")
            stdout, _ = await task
            if process.returncode != 0 or len(stdout) > 2_000_000:
                raise VaultError("Private document extraction unavailable")
            result = json.loads(stdout)
            self.vault.active(client, capability)
            return {
                "document_id": identifier,
                "name": document["name"],
                "doc_type": meta.get("doc_type", "other"),
                "metadata": meta,
                **result,
            }
        finally:
            if process.returncode is None:
                with contextlib.suppress(psutil.NoSuchProcess):
                    for child in psutil.Process(process.pid).children(recursive=True):
                        with contextlib.suppress(psutil.NoSuchProcess):
                            child.kill()
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
            await process.wait()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
