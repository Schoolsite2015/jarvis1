"""Small Windows EXE entry point for the installed, project-backed native app."""

import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> None:
    installation = Path(sys.executable).resolve().parent
    try:
        configuration = json.loads((installation / "installation.json").read_text(encoding="utf-8-sig"))
        project = Path(configuration["project_root"]).resolve(strict=True)
        python = project / ".venv/Scripts/pythonw.exe"
        if not python.is_file() or not (project / "backend/desktop/runtime.py").is_file():
            raise RuntimeError("The JARVIS project or Python environment has moved. Run package-desktop.ps1 again.")
        environment = os.environ.copy()
        environment.pop("JARVIS_TEST_MODE", None)
        # Restore the OS DLL search path before launching the external .venv Python.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        log_dir = Path(os.environ["LOCALAPPDATA"]) / "JARVIS/data/logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "launcher.log").open("ab") as output:
            subprocess.Popen([str(python), "-m", "backend.desktop"], cwd=project,
                             env=environment, stdout=output, stderr=output,
                             creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception as error:
        ctypes.windll.user32.MessageBoxW(0, str(error), "JARVIS launcher", 0x10)


if __name__ == "__main__":
    main()
