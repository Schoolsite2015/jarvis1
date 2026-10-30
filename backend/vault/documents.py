"""Private document bytes in the existing vault, never ordinary document indexes."""

import asyncio
import base64
import contextlib
import hashlib
import json
import re
import secrets
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import psutil
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from backend.security import private_mode
from backend.vault.crypto import VaultError
from backend.vault.service import VaultService

MAX_UPLOAD = 10 * 1024 * 1024
SUFFIXES = {".txt", ".pdf", ".docx", ".png", ".jpg", ".jpeg"}


class PrivateDocuments:
    def __init__(self, vault: VaultService) -> None:
        self.vault = vault

    def stage(self, client: str, capability: str, name: str, data: bytes) -> dict[str, str]:
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            if len(self.vault.document_drafts) >= 5:
                raise VaultError("Document draft limit reached; lock to clear")
            if not re.fullmatch(r"[^/\\:\x00-\x1f]{1,120}", name) or Path(name).suffix.lower() not in SUFFIXES or not 1 <= len(data) <= MAX_UPLOAD:
                raise VaultError("Choose TXT, PDF, DOCX, PNG or JPEG up to 10 MiB")
            identifier = uuid.uuid4().hex
            payload = {"name": name, "sha256": hashlib.sha256(data).hexdigest(), "bytes": base64.b64encode(data).decode()}
            nonce = secrets.token_bytes(12)
            aad = json.dumps(["jarvis-private-document-1", lease["identity"], identifier]).encode()
            cipher = AESGCM(bytes(lease["key"])).encrypt(nonce, json.dumps(payload).encode(), aad)
            self.vault.active(client, capability)
            self.vault.document_drafts[identifier] = {"lease_id": lease["id"], "nonce": nonce, "cipher": cipher}
            return {"document_id": identifier, "document_hash": hashlib.sha256(nonce + cipher).hexdigest(), "lease_id": lease["id"]}

    def draft(self, client: str, capability: str, args: dict[str, str], operation: str | None = None) -> dict[str, Any]:
        with private_mode.mutex:
            lease = self.vault.active(client, capability)
            draft = self.vault.document_drafts.get(args["document_id"])
            if not draft or draft["lease_id"] != lease["id"] or args["lease_id"] != lease["id"] or hashlib.sha256(draft["nonce"] + draft["cipher"]).hexdigest() != args["document_hash"]:
                raise VaultError("Private document draft changed or expired")
            if not operation:
                return {"description": "Save this explicitly selected document encrypted in the existing private vault. No website upload or ordinary indexing is authorized.", "document_id": args["document_id"]}
            with self.vault.store.connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute("CREATE TABLE IF NOT EXISTS private_documents(id TEXT PRIMARY KEY, operation_id TEXT UNIQUE, nonce BLOB NOT NULL, cipher BLOB NOT NULL)")
                if connection.execute("SELECT COUNT(*) FROM private_documents").fetchone()[0] >= 50:
                    raise VaultError("Private document capacity reached")
                connection.execute("INSERT INTO private_documents VALUES(?,?,?,?)", (args["document_id"], operation, draft["nonce"], draft["cipher"]))
                row = connection.execute("SELECT nonce,cipher FROM private_documents WHERE id=?", (args["document_id"],)).fetchone()
                if not row or bytes(row["cipher"]) != draft["cipher"]:
                    raise VaultError("Private document write verification failed")
                self.vault.active(client, capability)
            self.vault.document_drafts.pop(args["document_id"])
            return {"document_id": args["document_id"], "saved": True}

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

    def catalog(self, client: str, capability: str) -> list[dict[str, str]]:
        with private_mode.mutex:
            self.vault.active(client, capability)
            with self.vault.store.connect() as connection:
                if not connection.execute("SELECT 1 FROM sqlite_master WHERE name='private_documents'").fetchone():
                    return []
                identifiers = [row[0] for row in connection.execute("SELECT id FROM private_documents LIMIT 50")]
            return [{"document_id": identifier, "name": self.read(client, capability, identifier)["name"]} for identifier in identifiers]

    async def extract(self, client: str, capability: str, identifier: str) -> dict[str, Any]:
        document = self.read(client, capability, identifier)
        process = await asyncio.create_subprocess_exec(sys.executable, "-m", "backend.documents.private_worker", stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, cwd=str(Path(__file__).resolve().parents[2]),
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        task = asyncio.create_task(process.communicate(Path(document["name"]).suffix.lower().encode() + b"\n" + document["data"]))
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
            return {"document_id": identifier, "name": document["name"], **result}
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
