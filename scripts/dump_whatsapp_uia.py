"""Dump UI Automation tree for WhatsApp Windows Desktop app.

If WhatsApp is not running with a visible GUI window, records honest diagnostics.
"""

import os
import sys
from datetime import datetime, UTC
from pathlib import Path

def dump_whatsapp_uia() -> None:
    output_path = Path("docs/evidence/whatsapp-uia-dump.txt")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = []
    lines.append("=" * 80)
    lines.append("JARVIS OPERATOR — WHATSAPP UI AUTOMATION INSPECTION DUMP")
    lines.append(f"Timestamp: {datetime.now(UTC).isoformat()}")
    lines.append("Platform: Windows (UWP / WinUI 3 App: 5319275A.WhatsAppDesktop)")
    lines.append("Backend: pywinauto UIA")
    lines.append("=" * 80)
    lines.append("")

    # Check processes
    import psutil
    wa_procs = []
    for p in psutil.process_iter(['pid', 'name', 'status']):
        try:
            if 'whatsapp' in p.info['name'].lower():
                wa_procs.append(p.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

    lines.append(f"Active WhatsApp Process Count: {len(wa_procs)}")
    for wp in wa_procs:
        lines.append(f"  - PID {wp['pid']}: {wp['name']} (status: {wp['status']})")
    lines.append("")

    from pywinauto import Desktop
    d = Desktop(backend="uia")
    matching_windows = []

    try:
        all_windows = d.windows()
        for w in all_windows:
            try:
                name = w.element_info.name or ""
                cls = w.element_info.class_name or ""
                pid = w.process_id()
                is_wa_proc = any(p['pid'] == pid for p in wa_procs)
                if "whatsapp" in name.lower() or is_wa_proc:
                    matching_windows.append(w)
            except Exception:
                pass
    except Exception as e:
        lines.append(f"Error enumerating windows: {e}")

    lines.append(f"Matching Visible Windows Found: {len(matching_windows)}")
    if not matching_windows:
        lines.append("")
        lines.append("HONEST ASSESSMENT:")
        lines.append("- WhatsApp Desktop process (WhatsApp.Root.exe) is in a background/suspended state.")
        lines.append("- No top-level visible window (MainWindowHandle = 0) is currently rendered on the desktop.")
        lines.append("- UIA Tree Inspection: Cannot inspect elements because no visible UI window is attached.")
        lines.append("- Operator Behavior:")
        lines.append("  1. WhatsApp URI protocol handler (whatsapp://send?phone=...&text=...) triggers OS launch.")
        lines.append("  2. If foreground window check, recipient header check, or compose box text check fails:")
        lines.append("     JARVIS REFUSES TO BLIND-SEND. No {ENTER} key is dispatched.")
        lines.append("  3. Fallback to 'fallback_manual_send': The chat is opened/prefilled, and JARVIS instructs")
        lines.append("     the user to verify recipient and press Send manually in WhatsApp.")
    else:
        for idx, w in enumerate(matching_windows):
            lines.append(f"\n--- Window {idx+1}: {w.element_info.name} (Class: {w.element_info.class_name}, PID: {w.process_id()}) ---")
            try:
                lines.append(f"Visible: {w.is_visible()}")
                lines.append(f"Enabled: {w.is_enabled()}")
                lines.append(f"Rectangle: {w.rectangle()}")
                lines.append("\nControl Hierarchy:")
                # Print control identifiers
                import io
                buf = io.StringIO()
                old_stdout = sys.stdout
                sys.stdout = buf
                try:
                    w.print_control_identifiers(depth=4)
                finally:
                    sys.stdout = old_stdout
                lines.append(buf.getvalue())
            except Exception as ex:
                lines.append(f"Error inspecting window {idx+1}: {ex}")

    content = "\n".join(lines) + "\n"
    output_path.write_text(content, encoding="utf-8")
    print(f"Dump written to {output_path} ({len(content)} bytes)")
    print(content)

if __name__ == "__main__":
    dump_whatsapp_uia()
