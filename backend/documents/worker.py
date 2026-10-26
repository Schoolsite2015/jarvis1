"""Owned parser process. Fixed binary stdin protocol; no user shell commands."""

import json
import logging
import sys

from backend.documents.text import MAX_BYTES, ExtractionError, parse_text


def main() -> None:
    logging.disable(logging.CRITICAL)
    try:
        suffix = sys.stdin.buffer.readline(16).decode("ascii").strip()
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
        result = {"success": True, **parse_text(data, suffix)}
    except ExtractionError as exc:
        result = {"success": False, "error": str(exc)}
    except Exception:
        # Parser exceptions may contain document content; never log or forward them.
        result = {"success": False, "error": "Document could not be parsed; no index was saved"}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
