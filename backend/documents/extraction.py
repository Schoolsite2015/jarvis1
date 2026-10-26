"""Cancelable, time/memory-bounded parsing of an exact approved byte stream."""

import asyncio
import contextlib
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

from backend.documents.text import MAX_BYTES, SUPPORTED_TEXT_TYPES, ExtractionError
from backend.security.kill_switch import kill_switch
from backend.storage.personal import document_fingerprint

PARSER_TIMEOUT = 15.0
PARSER_MEMORY_BYTES = 512 * 1024 * 1024


async def extract_document(source_path: str, expected_sha256: str) -> dict[str, Any]:
    if kill_switch.is_halted:
        raise ExtractionError("Emergency stop is active")
    fingerprint = await asyncio.to_thread(document_fingerprint, source_path)
    if fingerprint["sha256"] != expected_sha256:
        raise ExtractionError("Document changed since selection; inspect and approve it again")
    suffix = Path(source_path).suffix.lower()
    if suffix not in SUPPORTED_TEXT_TYPES:
        raise ExtractionError("OCR is unavailable here; choose TXT, a PDF text layer, or DOCX")

    def read_exact() -> bytes:
        with Path(source_path).open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != expected_sha256:
            raise ExtractionError("Document changed during extraction; no index was saved")
        return data

    data = await asyncio.to_thread(read_exact)
    process = await asyncio.create_subprocess_exec(
        sys.executable, "-m", "backend.documents.worker",
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        cwd=str(Path(__file__).resolve().parents[2]),
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    communication = asyncio.create_task(process.communicate(suffix.encode("ascii") + b"\n" + data))
    started = time.monotonic()
    try:
        while not communication.done():
            if kill_switch.is_halted:
                raise ExtractionError("Emergency stop interrupted extraction; no index was saved")
            if time.monotonic() - started > PARSER_TIMEOUT:
                raise ExtractionError("Extraction exceeded the 15-second parser limit; no index was saved")
            with contextlib.suppress(psutil.NoSuchProcess):
                if psutil.Process(process.pid).memory_info().rss > PARSER_MEMORY_BYTES:
                    raise ExtractionError("Extraction exceeded the 512 MiB parser memory limit; no index was saved")
            await asyncio.sleep(0.05)
        stdout, _ = await communication
        if process.returncode != 0 or len(stdout) > 2 * 1024 * 1024:
            raise ExtractionError("Parser unavailable or output limit exceeded; no index was saved")
        result: dict[str, Any] = json.loads(stdout.decode("utf-8"))
        if not result.get("success"):
            raise ExtractionError(result.get("error", "Document extraction unavailable"))
        return result
    finally:
        if process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
        await process.wait()
        if not communication.done():
            communication.cancel()
        with contextlib.suppress(asyncio.CancelledError, BrokenPipeError, ConnectionResetError):
            await communication
