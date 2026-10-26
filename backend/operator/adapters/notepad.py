"""Compatibility adapter; document interaction uses the shared ComputerOperator."""

import asyncio
import hashlib
from pathlib import Path
from typing import Any

from backend.operator.computer import ComputerOperator, ComputerOperatorError

NotepadAdapterError = ComputerOperatorError


class NotepadAdapter(ComputerOperator):
    def __init__(self) -> None:
        super().__init__()
        self._backend = "uia"

    def launch_notepad(self) -> int:
        from backend.tools.application_launcher import launch_application

        result = asyncio.run(launch_application("notepad"))
        return int(result["handle"])

    @staticmethod
    def verify_file_on_disk(file_path: str, expected_content: str | None = None) -> dict[str, Any]:
        path = Path(file_path)
        if not file_path or not path.is_file():
            return {"verified": False, "error": f"File does not exist: {path}"}
        data = path.read_bytes()
        content_match = True
        if expected_content is not None:
            try:
                actual = data.decode("utf-8-sig").replace("\r\n", "\n")
                content_match = actual == expected_content.replace("\r\n", "\n")
            except UnicodeError:
                content_match = False
        return {"verified": content_match, "path": str(path.resolve()), "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(), "content_match": content_match}
