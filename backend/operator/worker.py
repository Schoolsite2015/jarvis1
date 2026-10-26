"""Bounded, disposable UIA worker. Structured stdin only; never evaluates model code."""

import contextlib
import json
import sys

# UI Automation client calls belong in an MTA, separate from the assistant's UI.
sys.coinit_flags = 0  # type: ignore[attr-defined]

from backend.operator.computer import ComputerOperator  # noqa: E402

OPERATIONS = {"new_document", "type_text", "verify_text", "save_as", "inspect_ui"}


def main() -> None:
    request = json.loads(sys.stdin.read())
    operation = request["operation"]
    if operation not in OPERATIONS:
        raise ValueError("Unsupported desktop worker operation")
    operator = ComputerOperator()
    operator.process_ids = [int(pid) for pid in request.get("process_ids", [])]
    try:
        # Keep library diagnostic output out of the structured result channel.
        with contextlib.redirect_stdout(sys.stderr):
            result = getattr(operator, operation)(*request.get("args", []), **request.get("kwargs", {}))
        print(json.dumps({"ok": True, "result": result}), flush=True)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), flush=True)


if __name__ == "__main__":
    main()
