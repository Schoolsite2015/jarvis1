"""Verified UIA document primitives shared by desktop workflows, with cooperative stop."""

import ctypes
import sys
import threading
import time
from pathlib import Path
from typing import Any

import psutil

from backend.operator.adapters.secure_blocklist import assert_safe_target
from backend.security.kill_switch import kill_switch
from backend.security.private_mode import refuse, shield


class ComputerOperatorError(RuntimeError):
    pass


class ComputerOperator:
    def __init__(self) -> None:
        self.cancelled = threading.Event()
        self.process_ids: list[int] = []

    def check_active(self) -> None:
        if self.cancelled.is_set() or kill_switch.is_halted:
            raise ComputerOperatorError("Desktop operation cancelled by emergency stop")

    def wait_for_state(self, predicate: Any, timeout: float = 8, description: str = "expected UI state") -> Any:
        deadline = time.monotonic() + timeout
        while True:
            self.check_active()
            value = predicate()
            if value:
                return value
            if time.monotonic() >= deadline:
                raise ComputerOperatorError(f"Timed out observing {description}; no side effect will be retried")
            self.cancelled.wait(0.1)

    @shield(refuse)
    def window(self, handle: int) -> Any:
        self.check_active()
        sys.coinit_flags = 0  # type: ignore[attr-defined]
        import comtypes
        from pywinauto import Desktop

        comtypes.CoInitializeEx(0)
        win = Desktop(backend="uia").window(handle=handle).wrapper_object()
        if self.process_ids and win.process_id() not in self.process_ids:
            raise ComputerOperatorError("Window process identity changed; refusing stale target handle")
        assert_safe_target(win.window_text(), psutil.Process(win.process_id()).name())
        if not win.is_visible() or not win.is_enabled():
            raise ComputerOperatorError("Target window unavailable or blocked by a modal dialog")
        return win

    @shield(refuse)
    def focus_window(self, win: Any) -> None:
        self.check_active()
        assert_safe_target(win.window_text(), psutil.Process(win.process_id()).name())
        win.set_focus()
        user = ctypes.WinDLL("user32")
        user.GetForegroundWindow.restype = ctypes.c_void_p
        self.wait_for_state(lambda: int(user.GetForegroundWindow() or 0) == win.handle, 3)

    @shield(refuse)
    def assert_focus(self, win: Any) -> None:
        self.check_active()
        user = ctypes.WinDLL("user32")
        user.GetForegroundWindow.restype = ctypes.c_void_p
        if int(user.GetForegroundWindow() or 0) != win.handle:
            raise ComputerOperatorError("Focus changed unexpectedly; input stopped without replay")

    @shield(refuse)
    def inspect_ui(self, handle: int) -> list[dict[str, Any]]:
        win = self.window(handle)
        results = []
        for control in win.descendants()[:150]:
            info = control.element_info
            if getattr(info, "is_password", False):
                continue
            results.append({"control_type": info.control_type, "auto_id": info.automation_id,
                            "name": info.name, "enabled": control.is_enabled()})
        return results

    @shield(refuse)
    def editor(self, win: Any) -> Any:
        controls = [c for c in win.descendants() if c.element_info.control_type in ("Document", "Edit")
                    and c.is_visible() and c.is_enabled()]
        # A document control is preferred over auxiliary search/filename edit fields.
        documents = [c for c in controls if c.element_info.control_type == "Document"]
        controls = documents or controls
        if len(controls) != 1:
            raise ComputerOperatorError("The target editor is missing or ambiguous")
        control = controls[0]
        info = control.element_info
        assert_safe_target(win.window_text(), control_info={"name": info.name, "auto_id": info.automation_id})
        if getattr(info, "is_password", False):
            raise ComputerOperatorError("Password fields are protected")
        return control

    @staticmethod
    @shield(refuse)
    def read_text(control: Any) -> str:
        try:
            return str(control.iface_value.CurrentValue)
        except Exception:
            try:
                return str(control.iface_text.DocumentRange.GetText(-1)).replace("\r\n", "\n")
            except Exception as exc:
                raise ComputerOperatorError("Accessible editor readback unavailable") from exc

    @shield(refuse)
    def verify_text(self, handle: int, text: str) -> dict[str, Any]:
        actual = self.read_text(self.editor(self.window(handle)))
        return {"verified": actual == text, "characters": len(actual)}

    @shield(refuse)
    def type_text(self, handle: int, text: str) -> bool:
        win = self.window(handle)
        self.focus_window(win)
        control = self.editor(win)
        actual = self.read_text(control)
        if actual == text:
            return True
        if actual:
            raise ComputerOperatorError("Editor contains unexpected text; refusing to overwrite or append")
        self.check_active()
        self.assert_focus(win)
        try:
            value = control.iface_value
        except Exception:
            value = None
        if value is not None:
            # If SetValue partially succeeds then raises, never fall through and type again.
            value.SetValue(text)
        else:
            control.set_focus()
            self.focus_window(win)
            # Literal escaping for pywinauto's key grammar, sent in bounded chunks.
            for chunk_start in range(0, len(text), 64):
                self.assert_focus(win)
                escaped = "".join("{" + c + "}" if c in "+^%~(){}" else c
                                  for c in text[chunk_start:chunk_start + 64])
                control.type_keys(escaped, with_spaces=True, with_newlines=True, pause=0.001)
        self.wait_for_state(lambda: self.verify_text(handle, text)["verified"], 3)
        return True

    @shield(refuse)
    def save_as(self, handle: int, target_file_path: str, content: str) -> str:
        target = Path(target_file_path)
        if target.exists():
            raise ComputerOperatorError("Save destination already exists; overwrite requires a separate reviewed operation")
        if not target.parent.is_dir():
            raise ComputerOperatorError("Save destination directory does not exist")
        win = self.window(handle)
        if not self.verify_text(handle, content)["verified"]:
            raise ComputerOperatorError("Editor does not exactly match the requested content")
        self.focus_window(win)
        self.check_active()
        win.type_keys("^+s")

        def locate_dialog() -> Any:
            from pywinauto import Desktop

            # Common dialogs may be separate top-level windows, owned by this process.
            for dialog in Desktop(backend="uia").windows(process=win.process_id()):
                if dialog.class_name() == "#32770" and dialog.is_visible():
                    return dialog
            for dialog in win.descendants(control_type="Window"):
                if dialog.class_name() == "#32770" and dialog.is_visible():
                    return dialog
            return None

        dialog = self.wait_for_state(locate_dialog, description="Save As dialog")
        self.focus_window(dialog)
        fields = [c for c in dialog.descendants(control_type="Edit")
                  if c.element_info.automation_id in ("1001", "FileNameControlHost") and c.is_visible()]
        if len(fields) != 1:
            raise ComputerOperatorError("Save As filename field is missing or ambiguous")
        self.check_active()
        fields[0].set_edit_text(str(target))
        if self.read_text(fields[0]) != str(target):
            raise ComputerOperatorError("Save As filename readback failed")
        buttons = [c for c in dialog.descendants(control_type="Button") if c.element_info.automation_id == "1"]
        if len(buttons) != 1:
            raise ComputerOperatorError("Save As action is missing or ambiguous")
        self.check_active()
        if target.exists():
            raise ComputerOperatorError("Save destination appeared during review; refusing overwrite")
        self.focus_window(dialog)
        self.assert_focus(dialog)
        buttons[0].click_input()
        user = ctypes.WinDLL("user32")
        user.IsWindowVisible.argtypes = [ctypes.c_void_p]
        self.wait_for_state(lambda: not user.IsWindowVisible(dialog.handle), description="Save As dialog closing")
        self.wait_for_state(target.is_file, description="saved file appearing on disk")
        from backend.operator.adapters.notepad import NotepadAdapter

        verification = NotepadAdapter.verify_file_on_disk(str(target), content)
        if not verification["verified"]:
            raise ComputerOperatorError("Saved file content does not match the requested text")
        return str(target)

    def release_inputs(self) -> None:
        self.cancelled.set()
        if sys.platform == "win32":
            user = ctypes.WinDLL("user32")
            # Release modifiers used by this operator's bounded key chords on stop.
            for key in (0x10, 0x11, 0x12):
                user.keybd_event(key, 0, 2, 0)

    @shield(refuse)
    def new_document(self, handle: int) -> None:
        win = self.window(handle)
        self.focus_window(win)
        self.check_active()
        win.type_keys("^n")
        self.wait_for_state(lambda: self.read_text(self.editor(self.window(handle))) == "")
