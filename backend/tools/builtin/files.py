"""Scoped file, document, productivity, and screenshot tools for Phase 6."""

import csv
import hashlib
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backend.core.logging import get_logger
from backend.security.permissions import PermissionTier
from backend.tools.allowlist import allowlist_manager
from backend.tools.base import BaseTool
from backend.tools.snapshots import snapshot_manager

logger = get_logger("tools.files")

SENSITIVE_FILENAME_PATTERNS = {
    ".env",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    ".pem",
    ".key",
    ".pfx",
    ".p12",
    ".token",
    ".secret",
}


def is_sensitive_path(path: Path) -> bool:
    """Return True if path matches sensitive credential/secret filenames."""
    if "private_vault" in {part.casefold() for part in path.resolve().parts}:
        return True
    name_lower = path.name.lower()
    suffix_lower = path.suffix.lower()
    if name_lower in SENSITIVE_FILENAME_PATTERNS:
        return True
    if suffix_lower in {".pem", ".key", ".pfx", ".p12"}:
        return True
    return any(p in name_lower for p in ["password", "secret", "credential", "id_rsa"])


# ============================================================================
# 1. Search Files Tool (T0)
# ============================================================================


class SearchFilesTool(BaseTool):
    """Searches for files matching pattern, extension, or name within allowlisted folders."""

    name = "search_files"
    description = (
        "Search files by name pattern, extension, or modified date within allowlisted directories."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "folder_path": {
                "type": "string",
                "description": "Folder to search in. Defaults to workspace or user directory.",
                "default": ".",
            },
            "pattern": {
                "type": "string",
                "description": "Wildcard pattern to match (e.g. '*.pdf', '*report*').",
                "default": "*",
            },
            "extension": {
                "type": "string",
                "description": "Optional file extension filter (e.g. '.docx', '.txt').",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of search results to return (default 50, max 100).",
                "default": 50,
            },
        },
        "required": [],
    }

    async def execute(
        self,
        folder_path: str = ".",
        pattern: str = "*",
        extension: str | None = None,
        max_results: int = 50,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        target_dir = allowlist_manager.validate_folder_path(folder_path)
        clamped_max = max(1, min(100, max_results))

        matches: list[dict[str, Any]] = []
        try:
            for item in target_dir.rglob(pattern):
                if len(matches) >= clamped_max:
                    break
                if item.is_file():
                    # Skip sensitive files and hidden system folders
                    if is_sensitive_path(item) or any(part.startswith(".") for part in item.parts):
                        continue
                    if extension and item.suffix.lower() != extension.lower():
                        continue

                    stat = item.stat()
                    matches.append(
                        {
                            "name": item.name,
                            "path": str(item),
                            "extension": item.suffix,
                            "size_bytes": stat.st_size,
                            "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
                        }
                    )
        except Exception as exc:
            logger.warning("SearchFiles error in %s: %s", target_dir, exc)

        return matches


# ============================================================================
# 2. Read Document Tool (T0)
# ============================================================================


class ReadDocumentTool(BaseTool):
    """Reads and extracts structured text from TXT, MD, CSV, PDF, DOCX, XLSX, and PPTX."""

    name = "read_document"
    description = (
        "Read document text with citations (supports .pdf, .docx, .xlsx, .pptx, .txt, .md, .csv)."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "Path to the document to read.",
            },
            "max_chars": {
                "type": "integer",
                "description": "Maximum characters to extract (default 20,000).",
                "default": 20000,
            },
        },
        "required": ["file_path"],
    }

    async def execute(
        self,
        file_path: str = "",
        max_chars: int = 20000,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if not file_path:
            return {"error": "file_path is required."}

        p = Path(file_path).resolve()
        allowlist_manager.validate_folder_path(p.parent)

        if not p.exists() or not p.is_file():
            return {"error": f"File '{file_path}' does not exist."}

        if is_sensitive_path(p):
            return {
                "error": "Access denied: Reading credentials or security keys is strictly blocked."
            }

        suffix = p.suffix.lower()
        extracted_text = ""
        metadata: dict[str, Any] = {
            "file_name": p.name,
            "extension": suffix,
            "size_bytes": p.stat().st_size,
        }

        try:
            if suffix in {".txt", ".md", ".py", ".json", ".log", ".html"}:
                with open(p, encoding="utf-8", errors="replace") as f:
                    extracted_text = f.read()

            elif suffix == ".csv":
                rows: list[str] = []
                with open(p, encoding="utf-8", errors="replace") as f:
                    reader = csv.reader(f)
                    for idx, row in enumerate(reader):
                        if idx > 200:
                            rows.append("... [CSV rows truncated]")
                            break
                        rows.append(", ".join(row))
                extracted_text = "\n".join(rows)

            elif suffix == ".pdf":
                from pypdf import PdfReader

                pdf_reader = PdfReader(str(p))
                metadata["pages_count"] = len(pdf_reader.pages)
                parts = []
                for i, page in enumerate(pdf_reader.pages):
                    t = page.extract_text() or ""
                    parts.append(f"--- Page {i + 1} ---\n{t.strip()}")
                extracted_text = "\n\n".join(parts)

            elif suffix == ".docx":
                import docx

                doc = docx.Document(str(p))
                parts = [para.text for para in doc.paragraphs if para.text.strip()]
                metadata["paragraphs_count"] = len(parts)
                extracted_text = "\n\n".join(parts)

            elif suffix == ".xlsx":
                import openpyxl

                wb = openpyxl.load_workbook(str(p), data_only=True)
                metadata["sheets"] = wb.sheetnames
                sheet_texts = []
                for sheet in wb.worksheets:
                    sheet_texts.append(f"=== Sheet: {sheet.title} ===")
                    for row in sheet.iter_rows(values_only=True, max_row=100):
                        row_vals = [str(cell) for cell in row if cell is not None]
                        if row_vals:
                            sheet_texts.append("\t".join(row_vals))
                extracted_text = "\n".join(sheet_texts)

            elif suffix == ".pptx":
                import pptx

                prs = pptx.Presentation(str(p))
                metadata["slides_count"] = len(prs.slides)
                slide_texts = []
                for idx, slide in enumerate(prs.slides):
                    texts = []
                    for shape in slide.shapes:
                        if shape.has_text_frame:
                            texts.append(shape.text.strip())
                    slide_texts.append(f"--- Slide {idx + 1} ---\n" + "\n".join(texts))
                extracted_text = "\n\n".join(slide_texts)

            else:
                return {
                    "error": (
                        f"Unsupported document format '{suffix}'. "
                        "Supported: .pdf, .docx, .xlsx, .pptx, .txt, .md, .csv"
                    )
                }

        except Exception as exc:
            logger.error("Failed reading document %s: %s", p.name, exc)
            return {"error": f"Document extraction failed: {exc}"}

        # Handle bounded output truncation
        was_truncated = len(extracted_text) > max_chars
        content = extracted_text[:max_chars] if was_truncated else extracted_text

        return {
            "status": "success",
            "metadata": metadata,
            "content": content,
            "total_characters": len(extracted_text),
            "was_truncated": was_truncated,
        }


# ============================================================================
# 3. Create Folder Tool (T2)
# ============================================================================


class CreateFolderTool(BaseTool):
    """Creates a new folder inside an allowlisted parent path."""

    name = "create_folder"
    description = "Create a new folder in an allowlisted directory."
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "parent_path": {
                "type": "string",
                "description": "Parent directory for the new folder.",
            },
            "folder_name": {
                "type": "string",
                "description": "Name of the new folder to create.",
            },
        },
        "required": ["parent_path", "folder_name"],
    }

    async def dry_run(
        self, parent_path: str = "", folder_name: str = "", **kwargs: Any
    ) -> dict[str, Any]:
        return {
            "action": "create_folder",
            "target": str(Path(parent_path) / folder_name),
            "simulated": True,
        }

    async def execute(
        self,
        parent_path: str = "",
        folder_name: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        folder_path = kwargs.get("folder_path")
        if folder_path and (not parent_path or not folder_name):
            p = Path(folder_path)
            parent_path = str(p.parent)
            folder_name = p.name

        if not parent_path or not folder_name:
            return {"error": "Both parent_path and folder_name are required."}

        parent_dir = allowlist_manager.validate_folder_path(parent_path)
        new_dir = (parent_dir / folder_name).resolve()

        if ".." in folder_name or "/" in folder_name or "\\" in folder_name:
            return {"error": "Invalid folder name: Path traversal separators are prohibited."}

        new_dir.mkdir(parents=True, exist_ok=True)
        return {
            "status": "created",
            "path": str(new_dir),
            "folder_name": folder_name,
        }


# ============================================================================
# 4. Move, Rename, and Copy File Tools (T2)
# ============================================================================


class MoveFileTool(BaseTool):
    """Moves or renames a file with pre-operation safety snapshots."""

    name = "move_file"
    description = "Move a file to a new location with automatic safety snapshot."
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "source_path": {"type": "string", "description": "Source file path."},
            "destination_path": {"type": "string", "description": "Destination file path."},
            "overwrite": {
                "type": "boolean",
                "description": "Allow overwrite if target exists.",
                "default": False,
            },
        },
        "required": ["source_path", "destination_path"],
    }

    async def dry_run(
        self, source_path: str = "", destination_path: str = "", **kwargs: Any
    ) -> dict[str, Any]:
        return {
            "action": "move_file",
            "source": source_path,
            "destination": destination_path,
            "simulated": True,
        }

    async def execute(
        self,
        source_path: str = "",
        destination_path: str = "",
        overwrite: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        src = Path(source_path).resolve()
        dest = Path(destination_path).resolve()

        allowlist_manager.validate_folder_path(src.parent)
        allowlist_manager.validate_folder_path(dest.parent)

        if not src.exists() or not src.is_file():
            return {"error": f"Source file '{source_path}' does not exist."}

        if is_sensitive_path(src) or is_sensitive_path(dest):
            return {"error": "Access denied: Moving credential or security keys is blocked."}

        if dest.exists() and not overwrite:
            return {
                "error": f"Destination '{destination_path}' already exists and overwrite is False."
            }

        # Create safety snapshot before move
        snapshot = await snapshot_manager.create_snapshot(src, action_type="move")

        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))

        return {
            "status": "moved",
            "source": str(src),
            "destination": str(dest),
            "snapshot_id": snapshot.get("snapshot_id"),
        }


class CopyFileTool(BaseTool):
    """Copies a file to an allowlisted destination."""

    name = "copy_file"
    description = "Copy a file to another allowlisted destination."
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "source_path": {"type": "string", "description": "Source file path."},
            "destination_path": {"type": "string", "description": "Destination file path."},
            "overwrite": {"type": "boolean", "description": "Allow overwrite.", "default": False},
        },
        "required": ["source_path", "destination_path"],
    }

    async def dry_run(
        self, source_path: str = "", destination_path: str = "", **kwargs: Any
    ) -> dict[str, Any]:
        return {
            "action": "copy_file",
            "source": source_path,
            "destination": destination_path,
            "simulated": True,
        }

    async def execute(
        self,
        source_path: str = "",
        destination_path: str = "",
        overwrite: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        src = Path(source_path).resolve()
        dest = Path(destination_path).resolve()

        allowlist_manager.validate_folder_path(src.parent)
        allowlist_manager.validate_folder_path(dest.parent)

        if not src.exists() or not src.is_file():
            return {"error": f"Source file '{source_path}' does not exist."}

        if dest.exists() and not overwrite:
            return {"error": f"Destination '{destination_path}' already exists."}

        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)

        return {
            "status": "copied",
            "source": str(src),
            "destination": str(dest),
        }


# ============================================================================
# 5. Safe Delete Tool (T4 - Reversible via Recycle Bin & Snapshot)
# ============================================================================


class SafeDeleteTool(BaseTool):
    """Deletes a file safely via Windows Recycle Bin with pre-operation snapshot."""

    name = "safe_delete"
    description = (
        "Delete a file safely via Windows Recycle Bin (T4 confirmation required, reversible)."
    )
    tier = PermissionTier.T4
    parameters_schema = {
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "Path of the file to delete to Recycle Bin.",
            },
        },
        "required": ["file_path"],
    }

    async def dry_run(self, file_path: str = "", **kwargs: Any) -> dict[str, Any]:
        p = Path(file_path).resolve()
        size_bytes = p.stat().st_size if p.exists() else 0
        return {
            "action": "recycle_bin_delete",
            "file_path": str(p),
            "file_size": size_bytes,
            "warning": "File will be moved to Windows Recycle Bin with rollback snapshot.",
            "simulated": True,
        }

    async def execute(self, file_path: str = "", **kwargs: Any) -> dict[str, Any]:
        import send2trash

        p = Path(file_path).resolve()
        allowlist_manager.validate_folder_path(p.parent)

        if not p.exists() or not p.is_file():
            return {"error": f"File '{file_path}' does not exist."}

        if is_sensitive_path(p):
            return {"error": "Access denied: Deleting security credentials via tool is blocked."}

        # 1. Take safety snapshot first for instant rollback guarantee
        snapshot = await snapshot_manager.create_snapshot(p, action_type="delete")

        # 2. Recycle via send2trash (strictly avoids permanent os.remove)
        send2trash.send2trash(str(p))

        return {
            "status": "recycled",
            "file_path": str(p),
            "snapshot_id": snapshot.get("snapshot_id"),
            "message": "File moved to Windows Recycle Bin. Safety snapshot retained.",
        }


# ============================================================================
# 6. Duplicate Finder Tool (T0 - Report Only)
# ============================================================================


class DuplicateFinderTool(BaseTool):
    """Identifies duplicate files by size and SHA-256 hash. Report only, never deletes."""

    name = "find_duplicates"
    description = (
        "Find duplicate files in an allowlisted folder by hash (report only, never auto-delete)."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "folder_path": {
                "type": "string",
                "description": "Directory to inspect for duplicates.",
            },
            "min_size_bytes": {
                "type": "integer",
                "description": "Minimum file size in bytes to include (default 1024).",
                "default": 1024,
            },
        },
        "required": ["folder_path"],
    }

    @staticmethod
    def _hash_file(path: Path) -> str:
        sha = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(65536):
                sha.update(chunk)
        return sha.hexdigest()

    async def execute(
        self,
        folder_path: str = "",
        min_size_bytes: int = 1024,
        **kwargs: Any,
    ) -> dict[str, Any]:
        target_dir = allowlist_manager.validate_folder_path(folder_path)

        by_size: dict[int, list[Path]] = {}
        for root, _, files in os.walk(target_dir):
            for file in files:
                p = Path(root) / file
                if not p.is_file() or is_sensitive_path(p):
                    continue
                try:
                    size = p.stat().st_size
                    if size >= min_size_bytes:
                        by_size.setdefault(size, []).append(p)
                except Exception:
                    continue

        duplicates: list[dict[str, Any]] = []
        for size, file_list in by_size.items():
            if len(file_list) < 2:
                continue

            by_hash: dict[str, list[str]] = {}
            for f in file_list:
                try:
                    h = self._hash_file(f)
                    by_hash.setdefault(h, []).append(str(f))
                except Exception:
                    continue

            for h, paths in by_hash.items():
                if len(paths) > 1:
                    duplicates.append(
                        {
                            "hash": h,
                            "size_bytes": size,
                            "copies_count": len(paths),
                            "files": paths,
                        }
                    )

        return {
            "total_duplicate_groups": len(duplicates),
            "duplicates": duplicates,
            "note": "Report-only diagnostic. Use safe_delete with confirmation to clean up.",
        }


# ============================================================================
# 7. Bulk Rename Tool (T2 with Dry-Run Preview)
# ============================================================================


class BulkRenameTool(BaseTool):
    """Renames multiple matching files with mandatory preview and safety snapshots."""

    name = "bulk_rename"
    description = "Batch rename files matching a pattern with mandatory dry-run preview."
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "folder_path": {"type": "string", "description": "Folder containing files."},
            "pattern": {"type": "string", "description": "Wildcard pattern (e.g. '*.txt')."},
            "find_text": {"type": "string", "description": "Substring to replace.", "default": ""},
            "replace_text": {
                "type": "string",
                "description": "Replacement substring.",
                "default": "",
            },
            "prefix": {"type": "string", "description": "Prefix to add.", "default": ""},
            "suffix": {
                "type": "string",
                "description": "Suffix to add before extension.",
                "default": "",
            },
            "execute_now": {
                "type": "boolean",
                "description": "Apply changes (False = preview only).",
                "default": False,
            },
        },
        "required": ["folder_path", "pattern"],
    }

    async def dry_run(
        self,
        folder_path: str = "",
        pattern: str = "*",
        find_text: str = "",
        replace_text: str = "",
        prefix: str = "",
        suffix: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        return await self._plan_renames(
            folder_path, pattern, find_text, replace_text, prefix, suffix
        )

    async def _plan_renames(
        self,
        folder_path: str,
        pattern: str,
        find_text: str,
        replace_text: str,
        prefix: str,
        suffix: str,
    ) -> dict[str, Any]:
        target_dir = allowlist_manager.validate_folder_path(folder_path)
        plan = []

        for p in sorted(target_dir.glob(pattern)):
            if not p.is_file() or is_sensitive_path(p):
                continue

            stem = p.stem
            ext = p.suffix

            if find_text:
                stem = stem.replace(find_text, replace_text)

            new_name = f"{prefix}{stem}{suffix}{ext}"
            new_path = p.parent / new_name

            if new_path != p:
                plan.append(
                    {
                        "original": str(p),
                        "proposed": str(new_path),
                        "new_name": new_name,
                    }
                )

        return {
            "planned_count": len(plan),
            "operations": plan,
            "folder": str(target_dir),
        }

    async def execute(
        self,
        folder_path: str = "",
        pattern: str = "*",
        find_text: str = "",
        replace_text: str = "",
        prefix: str = "",
        suffix: str = "",
        execute_now: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        plan_res = await self._plan_renames(
            folder_path, pattern, find_text, replace_text, prefix, suffix
        )
        if not execute_now:
            return {
                "status": "preview_only",
                "message": "Dry-run complete. Set execute_now=True with confirmation to apply.",
                **plan_res,
            }

        renamed = []
        for op in plan_res["operations"]:
            orig = Path(op["original"])
            prop = Path(op["proposed"])

            await snapshot_manager.create_snapshot(orig, action_type="rename")
            orig.rename(prop)
            renamed.append(str(prop))

        return {
            "status": "completed",
            "renamed_count": len(renamed),
            "files": renamed,
        }


# ============================================================================
# 8. Document Creation Tool (T2)
# ============================================================================


class GenerateDocumentTool(BaseTool):
    """Generates Word (.docx), Excel (.xlsx), PowerPoint (.pptx), or Markdown (.md) documents."""

    name = "generate_document"
    description = (
        "Generate a formatted Word, Excel, PowerPoint, or Markdown document without overwriting."
    )
    tier = PermissionTier.T2
    parameters_schema = {
        "type": "object",
        "properties": {
            "doc_type": {
                "type": "string",
                "enum": ["docx", "xlsx", "pptx", "md"],
                "description": "Document format to generate.",
            },
            "filename": {
                "type": "string",
                "description": "Filename (e.g. 'ProjectReport.docx').",
            },
            "title": {
                "type": "string",
                "description": "Document title.",
            },
            "sections": {
                "type": "array",
                "items": {"type": "object"},
                "description": "Content sections with 'heading' and 'content' or tabular data.",
            },
            "output_dir": {
                "type": "string",
                "description": "Output directory (defaults to user's Documents/JARVIS_Output).",
            },
        },
        "required": ["doc_type", "filename", "title"],
    }

    async def dry_run(
        self,
        doc_type: str = "docx",
        filename: str = "",
        title: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        return {
            "action": "generate_document",
            "doc_type": doc_type,
            "filename": filename,
            "title": title,
            "simulated": True,
        }

    async def execute(
        self,
        doc_type: str = "docx",
        filename: str = "",
        title: str = "",
        sections: list[dict[str, Any]] | None = None,
        output_dir: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        if not filename or not title:
            return {"error": "filename and title are required."}

        # Resolve output directory
        if output_dir:
            out_path = allowlist_manager.validate_folder_path(output_dir)
        else:
            user_docs = Path.home() / "Documents" / "JARVIS_Output"
            user_docs.mkdir(parents=True, exist_ok=True)
            out_path = user_docs

        # Ensure correct extension
        ext = f".{doc_type.lower()}"
        if not filename.lower().endswith(ext):
            filename += ext

        target_file = out_path / filename

        # Section 1.6 & Phase 6: Never overwrite existing files silently without asking
        if target_file.exists():
            base_stem = target_file.stem
            counter = 1
            while target_file.exists():
                target_file = out_path / f"{base_stem}_{counter}{ext}"
                counter += 1

        sec_list = sections or []

        try:
            if doc_type == "docx":
                import docx

                doc = docx.Document()
                doc.add_heading(title, level=0)

                for sec in sec_list:
                    h = sec.get("heading")
                    if h:
                        doc.add_heading(h, level=1)
                    c = sec.get("content")
                    if c:
                        doc.add_paragraph(str(c))
                    bullets = sec.get("bullets", [])
                    for b in bullets:
                        doc.add_paragraph(str(b), style="List Bullet")
                doc.save(str(target_file))

            elif doc_type == "xlsx":
                import openpyxl

                wb = openpyxl.Workbook()
                ws = wb.active
                ws.title = title[:30]

                # Write title banner
                ws.append([title])
                ws.append([])

                for sec in sec_list:
                    sec_title = sec.get("heading")
                    if sec_title:
                        ws.append([sec_title])
                    headers = sec.get("headers", [])
                    if headers:
                        ws.append(headers)
                    rows = sec.get("rows", [])
                    for r in rows:
                        ws.append(list(r) if isinstance(r, (list, tuple)) else [str(r)])
                    ws.append([])

                wb.save(str(target_file))

            elif doc_type == "pptx":
                import pptx

                prs = pptx.Presentation()
                # Title slide
                title_slide_layout = prs.slide_layouts[0]
                slide = prs.slides.add_slide(title_slide_layout)
                slide.shapes.title.text = title

                bullet_slide_layout = prs.slide_layouts[1]
                for sec in sec_list:
                    s = prs.slides.add_slide(bullet_slide_layout)
                    s.shapes.title.text = sec.get("heading", "Section")
                    tf = s.shapes.placeholders[1].text_frame
                    if sec.get("content"):
                        tf.text = str(sec.get("content"))
                    for b in sec.get("bullets", []):
                        p = tf.add_paragraph()
                        p.text = str(b)

                prs.save(str(target_file))

            elif doc_type == "md":
                md_lines = [f"# {title}\n"]
                for sec in sec_list:
                    if sec.get("heading"):
                        md_lines.append(f"## {sec['heading']}\n")
                    if sec.get("content"):
                        md_lines.append(f"{sec['content']}\n")
                    for b in sec.get("bullets", []):
                        md_lines.append(f"- {b}")
                    md_lines.append("")

                with open(target_file, "w", encoding="utf-8") as f:
                    f.write("\n".join(md_lines))

            else:
                return {"error": f"Unsupported doc_type '{doc_type}'."}

        except Exception as exc:
            logger.error("Failed creating document %s: %s", target_file, exc)
            return {"error": f"Failed generating document: {exc}"}

        return {
            "status": "created",
            "file_path": str(target_file),
            "file_name": target_file.name,
            "file_size": target_file.stat().st_size,
        }


# ============================================================================
# 9. OCR Tool (T0/T1 with Real Host Detection)
# ============================================================================


class PerformOCRTool(BaseTool):
    """Extracts text from images via Tesseract (honestly handles missing binary)."""

    name = "perform_ocr"
    description = (
        "Extract text from image using local Tesseract OCR (checks binary availability honestly)."
    )
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "image_path": {"type": "string", "description": "Path to image file to scan."},
        },
        "required": ["image_path"],
    }

    async def execute(self, image_path: str = "", **kwargs: Any) -> dict[str, Any]:
        if not image_path:
            return {"error": "image_path is required."}

        p = Path(image_path).resolve()
        allowlist_manager.validate_folder_path(p.parent)

        if not p.exists() or not p.is_file():
            return {"error": f"Image file '{image_path}' not found."}

        # Check for local Tesseract executable
        tesseract_exe = shutil.which("tesseract")
        if not tesseract_exe:
            # Check default Windows install path
            std_path = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
            if std_path.exists():
                tesseract_exe = str(std_path)

        # Honest reporting per Operating Rule 1 & 9
        if not tesseract_exe:
            return {
                "status": "unavailable",
                "error": (
                    "Tesseract OCR is not installed on this system. "
                    "To enable optical character recognition, install Tesseract OCR "
                    "(e.g., 'winget install UB-Mannheim.TesseractOCR') and ensure it is in PATH."
                ),
                "is_installed": False,
            }

        # If installed, run OCR securely via argument list
        import subprocess

        try:
            res = subprocess.run(
                [tesseract_exe, str(p), "stdout"],
                capture_output=True,
                text=True,
                timeout=15.0,
                shell=False,
            )
            return {
                "status": "success",
                "extracted_text": res.stdout.strip(),
                "is_installed": True,
            }
        except Exception as exc:
            return {"status": "failed", "error": str(exc), "is_installed": True}


# ============================================================================
# 10. Screenshot Tool (T1 - User Initiated)
# ============================================================================


class ScreenshotTool(BaseTool):
    """Captures a visible, user-initiated desktop screenshot."""

    name = "take_screenshot"
    description = "Capture an explicit, user-initiated screenshot of the primary display."
    tier = PermissionTier.T1
    parameters_schema = {
        "type": "object",
        "properties": {
            "output_folder": {
                "type": "string",
                "description": "Folder to save screenshot (default: Pictures/JARVIS_Screenshots).",
            },
        },
        "required": [],
    }

    async def execute(self, output_folder: str | None = None, **kwargs: Any) -> dict[str, Any]:
        from PIL import ImageGrab

        if output_folder:
            save_dir = allowlist_manager.validate_folder_path(output_folder)
        else:
            save_dir = Path.home() / "Pictures" / "JARVIS_Screenshots"
            save_dir.mkdir(parents=True, exist_ok=True)

        timestamp_str = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        filename = f"screenshot_{timestamp_str}.png"
        target_path = save_dir / filename

        img = ImageGrab.grab()
        img.save(str(target_path), "PNG")

        return {
            "status": "captured",
            "file_path": str(target_path),
            "file_name": filename,
            "width": img.width,
            "height": img.height,
            "timestamp": datetime.now(UTC).isoformat(),
        }
