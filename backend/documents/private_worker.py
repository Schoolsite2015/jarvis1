"""Isolated private parser; no indexing/logging/plaintext files or model calls."""

import base64
import json
import logging
import subprocess
import sys
from pathlib import Path

from backend.documents.text import ExtractionError, parse_text


def main() -> None:
    logging.disable(logging.CRITICAL)
    try:
        suffix = sys.stdin.buffer.readline(16).decode().strip()
        data = sys.stdin.buffer.read(10 * 1024 * 1024 + 1)
        if len(data) > 10 * 1024 * 1024:
            raise ExtractionError("Private document exceeds 10 MiB")
        result = None
        if suffix in {".txt", ".docx", ".pdf"}:
            try:
                result = {"available": True, **parse_text(data, suffix)}
            except ExtractionError:
                if suffix != ".pdf":
                    raise
        if result is None:
            if sys.platform != "win32":
                raise ExtractionError("Windows document OCR unavailable")
            completed = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(Path(__file__).with_name("private_ocr.ps1"))],
                input=suffix.encode() + b"\n" + base64.b64encode(data), capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW, check=False)
            if completed.returncode or len(completed.stdout) > 2_000_000:
                raise ExtractionError("Windows document OCR unavailable; manually review or provide a text-layer document")
            text = json.loads(completed.stdout.decode("utf-8-sig"))["text"]
            result = {"available": bool(text.strip()), "segments": [{"text": text, "location": "Windows document OCR — verify exact spelling and numbers"}], "method": "Windows document OCR"}
        result["candidates"] = [{"label": line.split(":", 1)[0].strip(), "value": line.split(":", 1)[1].strip(), "location": segment["location"]}
            for segment in result["segments"] for line in segment["text"].splitlines() if ":" in line and 1 <= len(line.split(":", 1)[0].strip()) <= 100 and line.split(":", 1)[1].strip()][:100]
    except Exception:
        result = {"available": False, "reason": "Extraction unavailable; no details were invented. Provide a supported text-layer document or enter the required fields manually.", "segments": [], "candidates": []}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode())


if __name__ == "__main__":
    main()
