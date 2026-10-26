"""Real Windows acceptance: isolated runtime and document; no messages or real forms."""

import asyncio
import os
import uuid
from pathlib import Path

runtime = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/test-runs" / ("operator-live-" + uuid.uuid4().hex)
runtime.mkdir(parents=True)
os.environ["JARVIS_DATA_DIR"] = str(runtime / "data")
os.environ["JARVIS_SECRETS_DIR"] = str(runtime / "secrets")

from backend.operator.engine import OperatorEngine  # noqa: E402
from backend.operator.known_folders import known_folder  # noqa: E402
from backend.operator.models import ExtractedSlots, OperatorAction  # noqa: E402
from backend.operator.recipe_loader import get_recipe  # noqa: E402
from backend.security.confirmation import confirmation_broker  # noqa: E402
from backend.tools.application_index import application_index  # noqa: E402
from backend.tools.application_launcher import launch_application, observe_application  # noqa: E402


async def main() -> None:
    print("REAL isolated runtime:", runtime, flush=True)
    entries = await asyncio.to_thread(application_index.refresh)
    print("REAL discovery:", len(entries), "entries; errors:", application_index.errors, flush=True)
    assert entries and not application_index.errors
    print("REAL redirected Desktop:", known_folder("desktop"), flush=True)
    for name in ("calculator", "chrome", "whatsapp"):
        result = await launch_application(name)
        print("REAL LAUNCH", name, result, flush=True)
        assert result["verified"] and result["window_handles"]
        repeated = await launch_application(name)
        assert repeated["reused"]
        print("PASS", name, "second request reused existing window", flush=True)
    entry = application_index.resolve("notepad")
    _, before = await observe_application(entry)
    engine = OperatorEngine()
    recipe = get_recipe("notepad_write_save")
    assert recipe
    slots = ExtractedSlots(action=OperatorAction.NOTEPAD_WRITE_SAVE, app="notepad", content="hello",
                           folder=str(runtime), file_name="hello.txt", raw_prompt="Controlled real UI test")
    preview = await engine.start_workflow(recipe, slots)
    print("REAL workflow preview:", preview["status"], "tier:", preview.get("tier"), flush=True)
    assert preview["status"] == "waiting_approval"
    confirmation_broker.resolve_decision(preview["approval_id"], "approve", "Authorized isolated development acceptance test")
    result = await engine.resume_approved_workflow(preview["run_id"], preview["approval_id"])
    print("REAL UI WORKFLOW:", result, flush=True)
    if result["status"] != "completed":
        def diagnose() -> None:
            import comtypes
            from pywinauto import Desktop

            comtypes.CoInitialize()
            pids = result.get("results", [{}])[0].get("output", {}).get("process_ids", [])
            for win in Desktop(backend="uia").windows(enabled_only=False):
                if win.process_id() in pids:
                    print("DIAGNOSTIC window", win.handle, win.class_name(), repr(win.window_text()), win.is_visible(), flush=True)
                    for control in win.descendants():
                        if control.element_info.control_type in ("Window", "Button", "Edit"):
                            print("DIAGNOSTIC control", control.element_info.control_type, control.element_info.automation_id, repr(control.element_info.name), control.class_name(), flush=True)

        await asyncio.to_thread(diagnose)
    assert result["status"] == "completed", result
    target = runtime / "hello.txt"
    assert target.read_text(encoding="utf-8-sig") == "hello"
    print("PASS saved file independently read from disk: exact hello", flush=True)
    for _ in range(20):
        duplicate = await engine.resume_approved_workflow(preview["run_id"], preview["approval_id"])
        assert duplicate["duplicate"]
    _, after = await observe_application(entry)
    assert len(after) <= len(before) + 1, (before, after)
    print("PASS 20 duplicate workflow resumes caused no extra launches or typing; window counts", len(before), "->", len(after), flush=True)
    # Close only the successfully saved test document, preserving other tabs/windows.
    handle = result["results"][0]["output"]["handle"]

    def close_owned_test_tab() -> None:
        win = engine.notepad.window(handle)
        if "hello.txt" not in win.window_text():
            raise RuntimeError("Test document title changed; tab preserved")
        engine.notepad.focus_window(win)
        win.type_keys("^w")

    await asyncio.to_thread(close_owned_test_tab)
    print("PASS closed only the saved acceptance-test tab", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
