"""Real Windows child privilege probe; no other process tokens or policy changes."""

import json
import sys
import time
from pathlib import Path

import pytest

from backend.desktop.standard_user import launch_standard_user


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process token semantics")
def test_actual_child_has_no_admin_authority_and_medium_integrity(tmp_path):
    probe = tmp_path / "probe.py"
    result = tmp_path / "result.json"
    probe.write_text("""import ctypes,json,sys,os
from pathlib import Path
import win32api,win32con,win32security
token=win32security.OpenProcessToken(win32api.GetCurrentProcess(),win32con.TOKEN_QUERY)
sid=win32security.GetTokenInformation(token,win32security.TokenIntegrityLevel)[0]
integrity=sid.GetSubAuthority(sid.GetSubAuthorityCount()-1)
token.Close()
pipe=os.pipe()
os.close(pipe[0]);os.close(pipe[1])
Path(sys.argv[1]).write_text(json.dumps({"administrator":bool(ctypes.windll.shell32.IsUserAnAdmin()),"integrity":integrity}))
""")
    assert (
        launch_standard_user(
            Path(sys.executable).with_name("pythonw.exe"),
            [str(probe), str(result)],
            tmp_path,
            wait=True,
        )
        == 0
    )
    for _ in range(50):
        if result.exists():
            break
        time.sleep(0.1)
    assert result.exists(), "Restricted child did not report its actual privilege state"
    assert json.loads(result.read_text()) == {"administrator": False, "integrity": 8192}
