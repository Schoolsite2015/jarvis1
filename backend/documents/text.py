"""Bounded text-layer parsers; no network, OCR, links, macros, or embedded execution."""

import io
import re
import zipfile
from typing import Any
from xml.etree import ElementTree

MAX_BYTES = 25 * 1024 * 1024
MAX_CHARACTERS = 200_000
MAX_SEGMENTS = 2000
SUPPORTED_TEXT_TYPES = {".txt", ".pdf", ".docx"}


class ExtractionError(ValueError):
    """A document cannot be safely extracted in this milestone."""


def parse_text(data: bytes, suffix: str) -> dict[str, Any]:
    if len(data) > MAX_BYTES:
        raise ExtractionError("Document exceeds the 25 MiB limit")
    segments: list[dict[str, str]] = []
    characters = 0

    def append(text: str, location: str) -> None:
        nonlocal characters
        text = text.replace("\x00", "").strip()
        if not text:
            return
        characters += len(text)
        if characters > MAX_CHARACTERS or len(segments) >= MAX_SEGMENTS:
            raise ExtractionError("Document exceeds the 200,000 character or 2,000 segment limit; no partial index saved")
        segments.append({"text": text, "location": location})

    if suffix == ".txt":
        try:
            text = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
        except UnicodeError as exc:
            raise ExtractionError("Text encoding unavailable; use UTF-8 or BOM-marked UTF-16") from exc
        if len(text) > MAX_CHARACTERS or "\x00" in text:
            raise ExtractionError("Text is binary or exceeds the 200,000 character limit")
        all_lines = text.splitlines()
        for start in range(0, len(all_lines), 30):
            lines = all_lines[start:start + 30]
            append("\n".join(lines), f"Lines {start + 1}–{start + len(lines)}")
        method = "plain text"
    elif suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise ExtractionError("Encrypted PDF extraction is unavailable; no password is requested")
        if len(reader.pages) > 100:
            raise ExtractionError("PDF exceeds the 100-page limit")
        for number, page in enumerate(reader.pages, 1):
            append(page.extract_text() or "", f"Page {number}")
        method = "PDF text layer"
    elif suffix == ".docx":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > 2000 or sum(entry.file_size for entry in entries) > 50 * 1024 * 1024:
                raise ExtractionError("DOCX expanded size or entry count exceeds the safe limit")
            if "word/document.xml" not in archive.namelist():
                raise ExtractionError("DOCX document body is unavailable")
            body = archive.read("word/document.xml")
            if len(body) > 8 * 1024 * 1024 or re.search(br"<!\s*(?:DOCTYPE|ENTITY)", body, re.IGNORECASE):
                raise ExtractionError("DOCX contains prohibited XML declarations or an oversized body")
            root = ElementTree.fromstring(body)
            namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            for number, paragraph in enumerate(root.findall(".//w:p", namespace), 1):
                append("".join(node.text or "" for node in paragraph.findall(".//w:t", namespace)), f"Paragraph {number}")
        method = "DOCX body paragraphs (including tables)"
    else:
        raise ExtractionError("OCR is unavailable here; images and scanned PDFs remain reference-only")
    if not segments:
        raise ExtractionError("No text layer found; OCR is unavailable here and no index was saved")
    return {"segments": segments, "method": method, "characters": characters}
