"""Windows built-in OCR adapter using Windows.Media.Ocr.

Provides text recognition from captured window surfaces to verify
chat recipients, compose contents, and message bubbles.
"""

import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from backend.core.logging import get_logger
from backend.security.private_mode import shield

logger = get_logger("operator.windows_ocr")


class WindowsOCREngine:
    """Manages text recognition using Windows.Media.Ocr."""

    def __init__(self) -> None:
        self._cached_languages: list[str] | None = None

    def get_installed_languages(self) -> list[str]:
        """Query available OCR language packs from Windows.Media.Ocr."""
        if self._cached_languages is not None:
            return self._cached_languages

        try:
            # First try native winrt / winsdk if installed
            try:
                import winsdk.windows.media.ocr as ocr  # type: ignore[import-not-found]
                langs = [str(lang.language_tag) for lang in ocr.OcrEngine.available_recognizer_languages]
                self._cached_languages = langs
                return langs
            except ImportError:
                pass

            # Fallback to PowerShell WinRT query (zero external pip packages needed)
            ps_cmd = (
                "[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null; "
                "[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }"
            )
            res = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0:
                lines = [line.strip() for line in res.stdout.strip().splitlines() if line.strip()]
                self._cached_languages = lines
                return lines
        except Exception as e:
            logger.debug("Failed querying OCR languages: %s", e)

        self._cached_languages = ["en-US"]
        return self._cached_languages

    def is_interactive_session(self) -> bool:
        """Verify whether an interactive graphical desktop session is available."""
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            user32 = ctypes.windll.user32
            # GetProcessWindowStation check
            h_winsta = user32.GetProcessWindowStation()
            if not h_winsta:
                return False
            # Check desktop window handle
            hwnd_desktop = user32.GetDesktopWindow()
            return bool(hwnd_desktop)
        except Exception:
            return False

    def ocr_image_file(self, image_path: Path | str, language: str = "en-US") -> dict[str, Any]:
        """Perform OCR on an image file using Windows.Media.Ocr."""
        img_p = Path(image_path).resolve()
        if not img_p.exists():
            return {"status": "error", "error": f"Image file not found: {img_p}", "text": ""}

        langs = self.get_installed_languages()
        # Fallback to en-GB if en-US is requested but not found, or first available
        target_lang = language if language in langs else ("en-US" if "en-US" in langs else (langs[0] if langs else "en-US"))

        ps_script = f"""
$ErrorActionPreference = 'Stop'
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null

$imagePath = '{str(img_p).replace("'", "''")}'
$file = [Windows.Storage.StorageFile]::GetFileFromPathAsync($imagePath).GetAwaiter().GetResult()
$stream = $file.OpenAsync([Windows.Storage.FileAccessMode]::Read).GetAwaiter().GetResult()
$decoder = [Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream).GetAwaiter().GetResult()
$bitmap = $decoder.GetSoftwareBitmapAsync().GetAwaiter().GetResult()

$lang = New-Object Windows.Globalization.Language('{target_lang}')
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
if (-not $engine) {{
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}}

$result = $engine.RecognizeAsync($bitmap).GetAwaiter().GetResult()
$output = @{{
    text = $result.Text
    line_count = $result.Lines.Count
    lines = @($result.Lines | ForEach-Object {{ $_.Text }})
}}
$output | ConvertTo-Json -Compress
"""
        try:
            res = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout.strip())
                return {
                    "status": "ok",
                    "text": data.get("text", "").strip(),
                    "lines": data.get("lines", []),
                    "language": target_lang,
                    "installed_languages": langs,
                }
            return {
                "status": "ocr_failed",
                "error": res.stderr.strip() or "Empty OCR output",
                "text": "",
                "installed_languages": langs,
            }
        except Exception as e:
            logger.warning("Windows OCR execution error: %s", e)
            return {"status": "error", "error": str(e), "text": "", "installed_languages": langs}

    @shield(lambda: {"status": "unavailable", "text": "", "error": "Private display open"})
    def capture_window_and_ocr(self, hwnd: int, language: str = "en-US") -> dict[str, Any]:
        """Capture specified window rect and perform OCR text extraction."""
        if not self.is_interactive_session():
            return {
                "status": "unavailable",
                "error": "No interactive desktop session active (screen capture unavailable)",
                "text": "",
            }

        import ctypes
        import tempfile
        from ctypes import wintypes

        from PIL import ImageGrab

        user32 = ctypes.windll.user32
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return {"status": "error", "error": "GetWindowRect failed", "text": ""}

        bbox = (rect.left, rect.top, rect.right, rect.bottom)
        if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
            return {"status": "error", "error": f"Invalid window dimensions: {bbox}", "text": ""}

        tmp_dir = Path(tempfile.gettempdir()) / "jarvis_ocr"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_img = tmp_dir / f"w_{hwnd}_{os.getpid()}.png"

        try:
            img = ImageGrab.grab(bbox=bbox)
            img.save(str(tmp_img))
            res = self.ocr_image_file(tmp_img, language=language)
            return res
        except Exception as e:
            return {"status": "error", "error": str(e), "text": ""}
        finally:
            if tmp_img.exists():
                with contextlib.suppress(Exception):
                    tmp_img.unlink()


windows_ocr = WindowsOCREngine()


def capture_window_and_ocr(hwnd: int, language: str = "en-US") -> dict[str, Any]:
    return windows_ocr.capture_window_and_ocr(hwnd, language)
