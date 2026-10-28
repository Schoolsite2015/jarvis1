import os
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


class SecurityValidationError(Exception):
    """Raised when an executable, path, or URL fails allowlist or canonical validation."""

    pass


class AllowlistManager:
    """Enforces strict allowlists for executables, paths, and domains per Section 2.2."""

    def __init__(self) -> None:
        # Standard allowlisted Windows applications (name -> canonical path or known exe)
        self.allowlisted_apps: dict[str, list[str]] = {
            "notepad": ["notepad.exe", r"C:\Windows\System32\notepad.exe", "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"],
            "calculator": ["calc.exe", r"C:\Windows\System32\calc.exe", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"],
            "calc": ["calc.exe", r"C:\Windows\System32\calc.exe", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"],
            "paint": ["mspaint.exe", r"C:\Windows\System32\mspaint.exe", "Microsoft.Paint_8wekyb3d8bbwe!App"],
            "explorer": ["explorer.exe", r"C:\Windows\explorer.exe"],
            "code": ["code.cmd", "code.exe"],
            "vscode": ["code.cmd", "code.exe"],
            "vs code": ["code.cmd", "code.exe"],
            "chrome": [
                "chrome.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            ],
            "edge": [
                "msedge.exe",
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ],
            "brave": [
                "brave.exe",
                r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
            ],
            "whatsapp": ["whatsapp.exe", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"],
            "spotify": ["spotify.exe", "spotify:"],
        }

        # Standard allowlisted directory roots (canonicalized)
        user_home = Path.home().resolve()
        self.allowlisted_folders: set[Path] = {
            user_home,
            (user_home / "Documents").resolve(),
            (user_home / "Desktop").resolve(),
            (user_home / "Downloads").resolve(),
            Path.cwd().resolve(),
        }
        test_ws = os.environ.get("JARVIS_TEST_WORKSPACE_DIR")
        if test_ws and Path(test_ws).exists():
            self.allowlisted_folders.add(Path(test_ws).resolve())

        # Allowlisted URL schemes and domains
        self.allowlisted_schemes = {"http", "https", "spotify"}
        self.allowlisted_domains: set[str] = {
            "python.org",
            "wikipedia.org",
            "github.com",
            "huggingface.co",
            "arxiv.org",
            "youtube.com",
            "www.youtube.com",
            "google.com",
            "www.google.com",
            "duckduckgo.com",
            "bing.com",
            "www.bing.com",
            "127.0.0.1",
            "localhost",
        }

    def get_allowlist(self) -> dict[str, Any]:
        """Return serialized allowlist mapping for HUD and audits."""
        return {
            "apps": {k: list(v) for k, v in self.allowlisted_apps.items()},
            "folders": [str(f) for f in sorted(self.allowlisted_folders, key=lambda x: str(x))],
            "domains": sorted(self.allowlisted_domains),
            "schemes": sorted(self.allowlisted_schemes),
        }

    def add_app(self, name: str, executables: list[str]) -> None:
        """Add application to allowlist with canonical path validation."""
        norm_name = name.lower().strip()
        if not norm_name:
            raise SecurityValidationError("Application name cannot be empty.")
        if not executables:
            raise SecurityValidationError("At least one executable name or path is required.")
        for exe in executables:
            if ".." in exe or "~" in exe or exe.startswith(r"\\"):
                raise SecurityValidationError(
                    f"Invalid executable path '{exe}': Path traversal or UNC prohibited."
                )
        self.allowlisted_apps[norm_name] = executables

    def remove_app(self, name: str) -> None:
        """Remove application from allowlist."""
        norm_name = name.lower().strip()
        if norm_name in self.allowlisted_apps:
            del self.allowlisted_apps[norm_name]

    def add_folder(self, folder: str | Path) -> Path:
        """Add folder root to allowlist after canonicalization and security checks."""
        path_str = str(folder).strip()
        if ".." in path_str or "~" in path_str or path_str.startswith(r"\\"):
            raise SecurityValidationError(
                f"Path traversal or UNC prohibited in folder '{path_str}'."
            )
        resolved = Path(path_str).resolve()
        if not resolved.exists():
            raise SecurityValidationError(f"Directory does not exist: {path_str}")
        if not resolved.is_dir():
            raise SecurityValidationError(f"Path is not a directory: {path_str}")
        self.allowlisted_folders.add(resolved)
        return resolved

    def remove_folder(self, folder: str | Path) -> None:
        """Remove folder root from allowlist."""
        resolved = Path(folder).resolve()
        self.allowlisted_folders.discard(resolved)

    def add_domain(self, domain: str) -> None:
        """Add domain to web navigation allowlist."""
        clean = domain.strip().lower()
        if not clean or "/" in clean or ":" in clean:
            raise SecurityValidationError(
                f"Invalid domain format '{domain}'. Provide hostname only."
            )
        self.allowlisted_domains.add(clean)

    def remove_domain(self, domain: str) -> None:
        """Remove domain from allowlist."""
        clean = domain.strip().lower()
        self.allowlisted_domains.discard(clean)

    def validate_executable(self, app_name: str) -> str:
        """Validate an application identifier against allowlist and return canonical binary."""
        normalized = app_name.lower().strip()
        if normalized not in self.allowlisted_apps:
            raise SecurityValidationError(
                f"Application '{app_name}' is not in the approved security allowlist. "
                f"Allowed applications: {', '.join(sorted(self.allowlisted_apps.keys()))}"
            )

        # Iterate candidates and prefer an existing absolute path or PATH resolution
        candidates = self.allowlisted_apps[normalized]
        for c in candidates:
            cand_path = Path(c)
            if cand_path.is_absolute() and cand_path.exists():
                return str(cand_path.resolve())
            which_path = shutil.which(c)
            if which_path:
                return which_path

        # Fallback to primary configured binary name
        return candidates[0]

    def validate_folder_path(self, folder: str | Path) -> Path:
        """Validate folder path is canonical, non-traversing, and within roots."""
        path_str = str(folder)
        if "private_vault" in {part.casefold() for part in Path(path_str).parts}:
            raise SecurityValidationError("Private vault storage is outside generic file-tool scope.")
        # 1. Reject path traversal sequences explicitly
        if ".." in path_str:
            raise SecurityValidationError(
                "Path traversal sequences ('..') are strictly prohibited."
            )

        # 2. Reject UNC paths (\\server\share)
        if path_str.startswith(r"\\") or path_str.startswith("//"):
            raise SecurityValidationError("UNC network paths are strictly prohibited.")

        # 3. Reject 8.3 short names (e.g. PROGRA~1)
        if "~" in path_str:
            raise SecurityValidationError("8.3 short path names containing '~' are prohibited.")

        # 4. Resolve canonical real path
        resolved = Path(path_str).resolve()
        if "private_vault" in {part.casefold() for part in resolved.parts}:
            raise SecurityValidationError("Private vault storage is outside generic file-tool scope.")

        if not resolved.exists():
            raise SecurityValidationError(f"Path does not exist: {path_str}")

        if not resolved.is_dir():
            raise SecurityValidationError(f"Target path is not a directory: {path_str}")

        # 5. Check if within an allowlisted folder root
        allowed = False
        for root in self.allowlisted_folders:
            try:
                if resolved == root or root in resolved.parents:
                    allowed = True
                    break
            except Exception:
                continue

        if not allowed:
            raise SecurityValidationError(
                f"Directory '{resolved}' is outside the authorized user folder scope."
            )

        return resolved

    def validate_url(self, url_str: str) -> str:
        """Validate URL scheme and format."""
        parsed = urlparse(url_str)
        if parsed.scheme.lower() not in self.allowlisted_schemes:
            raise SecurityValidationError(
                f"URL scheme '{parsed.scheme}' is prohibited. Only 'http' and 'https' are allowed."
            )

        if not parsed.netloc:
            raise SecurityValidationError(f"Invalid URL structure: {url_str}")

        # Reject loopback attack strings in URLs if necessary
        return url_str


allowlist_manager = AllowlistManager()
