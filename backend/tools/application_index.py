"""Refreshable Windows app inventory. Discovery never grants launch permission."""

import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from backend.core.config import get_settings
from backend.operator.adapters.secure_blocklist import assert_safe_target
from backend.tools.allowlist import SecurityValidationError, allowlist_manager

AUMID = re.compile(r"[A-Za-z0-9._-]+![A-Za-z0-9._-]+")
# Fixed inventory code only: no model/user strings enter a command interpreter.
INVENTORY_SCRIPT = r"""
$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new();
$apps=@(Get-StartApps | Select-Object Name,AppID);
$ws=New-Object -ComObject WScript.Shell;
$links=@(foreach($root in @([Environment]::GetFolderPath('StartMenu'),[Environment]::GetFolderPath('CommonStartMenu'))) {
 if(Test-Path -LiteralPath $root) { Get-ChildItem -LiteralPath $root -Filter *.lnk -Recurse | ForEach-Object {
  $s=$ws.CreateShortcut($_.FullName);
  [pscustomobject]@{Name=$_.BaseName;Target=$s.TargetPath;Arguments=$s.Arguments}
 }}
}); @{apps=$apps;links=$links} | ConvertTo-Json -Depth 4 -Compress
"""


def normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def validated_executable(raw: str) -> str:
    if not raw or ".." in raw or re.search(r"~\d", raw) or raw.startswith(("\\\\", "//")):
        raise SecurityValidationError("Unsafe executable target")
    path = Path(os.path.expandvars(raw.strip('"')))
    if not path.is_absolute():
        resolved = shutil.which(str(path))
        if not resolved:
            raise FileNotFoundError(raw)
        path = Path(resolved)
    if path.suffix.lower() != ".exe" or not path.is_file():
        raise SecurityValidationError("Only existing executable files are supported")
    for part in (path, *path.parents):
        if part.is_symlink() or getattr(part.stat(), "st_file_attributes", 0) & 0x400:
            raise SecurityValidationError("Executable reparse points are prohibited")
    assert_safe_target(path.name, process_name=path.name)
    return str(path.resolve())


@dataclass
class ApplicationEntry:
    id: str
    name: str
    display_name: str
    launch_method: str
    target: str
    application_type: str
    aliases: list[str] = field(default_factory=list)
    publisher: str | None = None
    last_discovery: str = ""
    last_successful_launch: str | None = None
    available: bool = True
    source: str = ""


class ApplicationIndex:
    def __init__(self) -> None:
        self.entries: list[ApplicationEntry] = []
        self.errors: list[str] = []
        self._lock = threading.RLock()
        self.refreshed_at: str | None = None
        self._permissions_key = ""
        self._approved_targets: dict[str, list[str]] = {}

    def refresh(self) -> list[ApplicationEntry]:
        with self._lock:
            found: dict[str, ApplicationEntry] = {}
            now = datetime.now(UTC).isoformat()
            self.errors = []

            def add(name: str, method: str, target: str, source: str) -> None:
                try:
                    assert_safe_target(name)
                    if method == "aumid":
                        if not AUMID.fullmatch(target):
                            return
                    else:
                        target = validated_executable(target)
                    key = hashlib.sha256((method + target.casefold()).encode()).hexdigest()[:24]
                    if key in found:
                        found[key].aliases.append(name)
                        return
                    found[key] = ApplicationEntry(
                        key, name, name, method, target,
                        "packaged" if method == "aumid" else "win32",
                        last_discovery=now, source=source,
                    )
                except (OSError, SecurityValidationError, RuntimeError):
                    return

            if sys.platform == "win32":
                try:
                    result = subprocess.run(
                        [str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"),
                         "-NoProfile", "-NonInteractive", "-Command", INVENTORY_SCRIPT],
                        capture_output=True, text=True, encoding="utf-8", errors="replace",
                        timeout=20, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
                    )
                    data = json.loads(result.stdout)
                    for row in data.get("apps") or []:
                        add(str(row["Name"]), "aumid", str(row["AppID"]), "start_apps")
                    for row in data.get("links") or []:
                        # Shortcut arguments may invoke scripts/installers; do not execute them.
                        if not row.get("Arguments"):
                            add(str(row["Name"]), "executable", str(row["Target"]), "start_menu_shortcut")
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    self.errors.append(f"Start Menu discovery unavailable: {type(exc).__name__}")
                try:
                    import winreg

                    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                            try:
                                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths",
                                                    0, winreg.KEY_READ | view) as key:
                                    for i in range(winreg.QueryInfoKey(key)[0]):
                                        name = winreg.EnumKey(key, i)
                                        with winreg.OpenKey(key, name) as child:
                                            target = str(winreg.QueryValueEx(child, "")[0])
                                            add(Path(name).stem, "executable", target, "registered_app_path")
                            except OSError:
                                continue
                except ImportError:
                    self.errors.append("Registry discovery unavailable")
            for name, targets in allowlist_manager.allowlisted_apps.items():
                for target in targets:
                    add(name, "executable", target, "configured_or_path")
            cache = get_settings().paths.data_dir / "application-index.json"
            history: dict[str, Any] = {}
            if cache.exists():
                with contextlib.suppress(OSError, ValueError, KeyError):
                    history = {entry["id"]: entry for entry in json.loads(cache.read_text(encoding="utf-8"))}
            for entry_key, entry in found.items():
                entry.last_successful_launch = history.get(entry_key, {}).get("last_successful_launch")
            self.entries = list(found.values())
            self.refreshed_at = now
            self._save()
            return self.entries

    def _save(self) -> None:
        cache = get_settings().paths.data_dir / "application-index.json"
        cache.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache.with_suffix(".tmp")
        temporary.write_text(json.dumps([asdict(e) for e in self.entries], indent=2), encoding="utf-8")
        temporary.replace(cache)

    def enabled_names(self, entry: ApplicationEntry) -> list[str]:
        permissions_key = repr(allowlist_manager.allowlisted_apps)
        if permissions_key != self._permissions_key:
            approved: dict[str, list[str]] = {}
            for alias, targets in allowlist_manager.allowlisted_apps.items():
                for target in targets:
                    try:
                        canonical = target if AUMID.fullmatch(target) else validated_executable(target)
                    except (OSError, SecurityValidationError, RuntimeError):
                        continue
                    approved.setdefault(canonical.casefold(), []).append(alias)
            self._approved_targets = approved
            self._permissions_key = permissions_key
        return list(dict.fromkeys(self._approved_targets.get(entry.target.casefold(), [])))

    def search(self, query: str = "") -> list[dict[str, Any]]:
        if self.refreshed_at is None:
            self.refresh()
        needle = normalize(query)
        scored: list[tuple[float, ApplicationEntry]] = []
        for entry in self.entries:
            names = [normalize(n) for n in [entry.name, *entry.aliases, *self.enabled_names(entry)]]
            score = max((1.0 if needle == n else 0.9 if needle in n else SequenceMatcher(None, needle, n).ratio()) for n in names) if needle else 1.0
            if score >= 0.65:
                scored.append((score, entry))
        return [dict(asdict(e), enabled=bool(self.enabled_names(e)), score=s)
                for s, e in sorted(scored, key=lambda pair: (-pair[0], pair[1].name))]

    def resolve(self, name: str) -> ApplicationEntry:
        # Fuzzy matches are suggestions only; ambiguous names never trigger an action.
        matches = [r for r in self.search(name) if r["score"] == 1 and r["enabled"]]
        if not matches:
            raise SecurityValidationError(f"Application '{name}' is unavailable or not enabled; inspect the application index")
        # Prefer a package identity over stubs such as calc.exe that exit after activation.
        matches.sort(key=lambda r: r["launch_method"] != "aumid")
        preferred = matches[0]
        same_method = [r for r in matches if r["launch_method"] == preferred["launch_method"]]
        if len(same_method) > 1:
            exact = [r for r in same_method if normalize(r["name"]) == normalize(name)]
            if len(exact) != 1:
                raise SecurityValidationError("Ambiguous application; choose an exact indexed name")
            preferred = exact[0]
        return next(e for e in self.entries if e.id == preferred["id"])

    def record_launch(self, entry: ApplicationEntry) -> None:
        with self._lock:
            entry.last_successful_launch = datetime.now(UTC).isoformat()
            self._save()


application_index = ApplicationIndex()
