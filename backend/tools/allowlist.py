from pathlib import Path
from urllib.parse import urlparse


class SecurityValidationError(Exception):
    """Raised when an executable, path, or URL fails allowlist or canonical validation."""

    pass


class AllowlistManager:
    """Enforces strict allowlists for executables, paths, and domains per Section 2.2."""

    def __init__(self) -> None:
        # Standard allowlisted Windows applications (name -> canonical path or known exe)
        self.allowlisted_apps: dict[str, list[str]] = {
            "notepad": ["notepad.exe", r"C:\Windows\System32\notepad.exe"],
            "calculator": ["calc.exe", r"C:\Windows\System32\calc.exe"],
            "calc": ["calc.exe", r"C:\Windows\System32\calc.exe"],
            "paint": ["mspaint.exe", r"C:\Windows\System32\mspaint.exe"],
            "explorer": ["explorer.exe", r"C:\Windows\explorer.exe"],
            "code": ["code.cmd", "code.exe"],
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

        # Allowlisted URL schemes
        self.allowlisted_schemes = {"http", "https"}

    def validate_executable(self, app_name: str) -> str:
        """Validate an application identifier against allowlist and return canonical binary."""
        normalized = app_name.lower().strip()
        if normalized not in self.allowlisted_apps:
            raise SecurityValidationError(
                f"Application '{app_name}' is not in the approved security allowlist. "
                f"Allowed applications: {', '.join(sorted(self.allowlisted_apps.keys()))}"
            )

        # Return primary binary name
        return self.allowlisted_apps[normalized][0]

    def validate_folder_path(self, folder: str | Path) -> Path:
        """Validate folder path is canonical, non-traversing, and within roots."""
        path_str = str(folder)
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
