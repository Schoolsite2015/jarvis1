"""Phase 6 Tests: Scoped Files, Multi-format Documents, Snapshots, and Knowledge Base."""

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.api.app import app
from backend.knowledge.indexer import KnowledgeIndexer, SearchKnowledgeTool, knowledge_indexer
from backend.tools.allowlist import allowlist_manager
from backend.tools.builtin.files import (
    BulkRenameTool,
    CopyFileTool,
    CreateFolderTool,
    DuplicateFinderTool,
    GenerateDocumentTool,
    MoveFileTool,
    PerformOCRTool,
    ReadDocumentTool,
    SafeDeleteTool,
    ScreenshotTool,
    SearchFilesTool,
)
from backend.tools.snapshots import snapshot_manager


@pytest.fixture
def temp_workspace(tmp_path: Path) -> Path:
    """Create a temporary allowlisted directory for file tests."""
    ws = tmp_path / "jarvis_test_workspace"
    ws.mkdir(parents=True, exist_ok=True)
    allowlist_manager.allowlisted_folders.add(ws.resolve())
    return ws


# ============================================================================
# 1. Search Files Tool Tests
# ============================================================================


@pytest.mark.asyncio
async def test_search_files_tool(temp_workspace: Path) -> None:
    (temp_workspace / "report_2026.txt").write_text("Quarterly financial report.", encoding="utf-8")
    (temp_workspace / "data.csv").write_text("a,b,c\n1,2,3", encoding="utf-8")
    (temp_workspace / "secret.env").write_text("API_KEY=12345", encoding="utf-8")

    sub = temp_workspace / "subfolder"
    sub.mkdir()
    (sub / "nested_report.txt").write_text("Nested document.", encoding="utf-8")

    tool = SearchFilesTool()

    # Search for *.txt
    results = await tool.execute(folder_path=str(temp_workspace), pattern="*.txt", recursive=True)
    assert len(results) == 2
    names = {r["name"] for r in results}
    assert "report_2026.txt" in names
    assert "nested_report.txt" in names

    # Sensitive files must be excluded
    all_files = await tool.execute(folder_path=str(temp_workspace), pattern="*", recursive=True)
    all_names = {r["name"] for r in all_files}
    assert "secret.env" not in all_names


# ============================================================================
# 2. Multi-Format Document Reader Tests
# ============================================================================


@pytest.mark.asyncio
async def test_read_document_txt_md_csv(temp_workspace: Path) -> None:
    tool = ReadDocumentTool()

    # TXT
    txt_file = temp_workspace / "sample.txt"
    txt_file.write_text("Stark Industries Flight Telemetry.", encoding="utf-8")
    res_txt = await tool.execute(file_path=str(txt_file))
    assert "Stark Industries Flight Telemetry" in res_txt["content"]
    assert res_txt["metadata"]["extension"] == ".txt"

    # MD
    md_file = temp_workspace / "notes.md"
    md_file.write_text("# Project Mark VII\n\nArmor diagnostics optimal.", encoding="utf-8")
    res_md = await tool.execute(file_path=str(md_file))
    assert "Armor diagnostics optimal" in res_md["content"]

    # CSV
    csv_file = temp_workspace / "telemetry.csv"
    csv_file.write_text("time,speed,altitude\n0,100,500\n1,200,1000", encoding="utf-8")
    res_csv = await tool.execute(file_path=str(csv_file))
    assert "time, speed, altitude" in res_csv["content"]
    assert "0, 100, 500" in res_csv["content"]


@pytest.mark.asyncio
async def test_read_document_office_formats(temp_workspace: Path) -> None:
    tool = ReadDocumentTool()

    # 1. DOCX
    import docx

    doc = docx.Document()
    doc.add_heading("JARVIS Architectural Overview", level=1)
    doc.add_paragraph("This is the core neural engine for Iron Man suits.")
    docx_file = temp_workspace / "specs.docx"
    doc.save(str(docx_file))

    res_docx = await tool.execute(file_path=str(docx_file))
    assert "JARVIS Architectural Overview" in res_docx["content"]
    assert "core neural engine" in res_docx["content"]

    # 2. XLSX
    import openpyxl  # type: ignore[import-untyped]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "SuitSensors"
    ws.append(["Sensor", "Reading", "Status"])
    ws.append(["Arc Reactor", 100, "Nominal"])
    xlsx_file = temp_workspace / "sensors.xlsx"
    wb.save(str(xlsx_file))

    res_xlsx = await tool.execute(file_path=str(xlsx_file))
    assert "Arc Reactor" in res_xlsx["content"]
    assert "Nominal" in res_xlsx["content"]
    assert "SuitSensors" in res_xlsx["metadata"]["sheets"]

    # 3. PPTX
    import pptx

    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "Stark Defense Briefing"
    slide.placeholders[1].text = "Repulsor beam recalibration completed."
    pptx_file = temp_workspace / "briefing.pptx"
    prs.save(str(pptx_file))

    res_pptx = await tool.execute(file_path=str(pptx_file))
    assert "Stark Defense Briefing" in res_pptx["content"]
    assert "Repulsor beam recalibration" in res_pptx["content"]

    # 4. PDF (generate minimal valid PDF using pypdf)
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    pdf_file = temp_workspace / "sample.pdf"
    with open(pdf_file, "wb") as f:
        writer.write(f)

    res_pdf = await tool.execute(file_path=str(pdf_file))
    assert res_pdf["metadata"]["pages_count"] == 1
    assert "content" in res_pdf


@pytest.mark.asyncio
async def test_read_document_truncation_and_sensitive_refusal(temp_workspace: Path) -> None:
    tool = ReadDocumentTool()

    # Bounded truncation
    long_file = temp_workspace / "long.txt"
    long_file.write_text("A" * 500, encoding="utf-8")
    res_trunc = await tool.execute(file_path=str(long_file), max_chars=50)
    assert len(res_trunc["content"]) == 50
    assert res_trunc["was_truncated"] is True
    assert res_trunc["total_characters"] == 500

    # Refusal on sensitive credential files
    env_file = temp_workspace / ".env"
    env_file.write_text("SUPER_SECRET=xyz", encoding="utf-8")
    res_sensitive = await tool.execute(file_path=str(env_file))
    assert "error" in res_sensitive
    assert "Access denied" in res_sensitive["error"]


# ============================================================================
# 3. Folder Creation, File Moving & Copying Tests
# ============================================================================


@pytest.mark.asyncio
async def test_create_folder_and_traversal_rejection(temp_workspace: Path) -> None:
    tool = CreateFolderTool()

    res = await tool.execute(parent_path=str(temp_workspace), folder_name="mission_data")
    assert res["status"] == "created"
    target = temp_workspace / "mission_data"
    assert target.exists() and target.is_dir()

    # Path traversal must be blocked
    res_trav = await tool.execute(parent_path=str(temp_workspace), folder_name="../escaped_folder")
    assert "error" in res_trav


@pytest.mark.asyncio
async def test_copy_and_move_file_with_snapshots(temp_workspace: Path) -> None:
    src = temp_workspace / "flight_plan.txt"
    src.write_text("Waypoint 1 -> Waypoint 2", encoding="utf-8")

    copy_tool = CopyFileTool()
    dest_copy = temp_workspace / "flight_plan_backup.txt"
    res_copy = await copy_tool.execute(source_path=str(src), destination_path=str(dest_copy))
    assert res_copy["status"] == "copied"
    assert src.exists() and dest_copy.exists()

    move_tool = MoveFileTool()
    dest_move = temp_workspace / "flight_plan_archived.txt"
    res_move = await move_tool.execute(source_path=str(src), destination_path=str(dest_move))
    assert res_move["status"] == "moved"
    assert not src.exists()
    assert dest_move.exists()
    assert res_move["snapshot_id"] is not None


# ============================================================================
# 4. Safe Delete, Windows Recycle Bin, and Snapshot Rollback Tests
# ============================================================================


@pytest.mark.asyncio
async def test_safe_delete_and_snapshot_restore(temp_workspace: Path) -> None:
    target = temp_workspace / "deletable_cache.txt"
    original_text = "Important system cache data to test rollback."
    target.write_text(original_text, encoding="utf-8")

    del_tool = SafeDeleteTool()

    # Dry run preview
    preview = await del_tool.dry_run(file_path=str(target))
    assert preview["action"] == "recycle_bin_delete"
    assert target.exists()  # Dry run must not delete file

    # Execute safe delete (mock send2trash to ensure cross-platform test reliability)
    with patch("send2trash.send2trash") as mock_trash:

        def fake_trash(p: str) -> None:
            Path(p).unlink()

        mock_trash.side_effect = fake_trash

        res_del = await del_tool.execute(file_path=str(target))
        assert res_del["status"] == "recycled"
        assert not target.exists()
        snapshot_id = res_del["snapshot_id"]
        assert snapshot_id is not None

    # Restore from safety snapshot
    restore_res = await snapshot_manager.restore_snapshot(snapshot_id)
    assert restore_res["status"] == "restored"
    assert target.exists()
    assert target.read_text(encoding="utf-8") == original_text


@pytest.mark.asyncio
async def test_safe_delete_sensitive_file_rejected(temp_workspace: Path) -> None:
    target = temp_workspace / "id_rsa"
    target.write_text("MOCK PRIVATE KEY", encoding="utf-8")

    del_tool = SafeDeleteTool()
    res = await del_tool.execute(file_path=str(target))
    assert "error" in res
    assert "Access denied" in res["error"]
    assert target.exists()


# ============================================================================
# 5. Duplicate Finder and Bulk Rename Tests
# ============================================================================


@pytest.mark.asyncio
async def test_duplicate_finder_tool(temp_workspace: Path) -> None:
    dup_content = "Identical telemetry stream log bytes."
    f1 = temp_workspace / "log_a.txt"
    f2 = temp_workspace / "log_b.txt"
    f3 = temp_workspace / "unique.txt"

    f1.write_text(dup_content, encoding="utf-8")
    f2.write_text(dup_content, encoding="utf-8")
    f3.write_text("Different log content", encoding="utf-8")

    dup_tool = DuplicateFinderTool()
    report = await dup_tool.execute(folder_path=str(temp_workspace), min_size_bytes=1)

    assert report["total_duplicate_groups"] == 1
    group = report["duplicates"][0]
    assert len(group["files"]) == 2
    paths_str = " ".join(group["files"])
    assert "log_a.txt" in paths_str
    assert "log_b.txt" in paths_str


@pytest.mark.asyncio
async def test_bulk_rename_dry_run_and_execution(temp_workspace: Path) -> None:
    (temp_workspace / "telemetry_temp1.txt").write_text("1", encoding="utf-8")
    (temp_workspace / "telemetry_temp2.txt").write_text("2", encoding="utf-8")

    rename_tool = BulkRenameTool()

    # Dry-run preview
    preview = await rename_tool.dry_run(
        folder_path=str(temp_workspace),
        pattern="telemetry_*.txt",
        find_text="temp",
        replace_text="final",
    )
    assert preview["planned_count"] == 2
    assert (temp_workspace / "telemetry_temp1.txt").exists()

    # Execution
    exec_res = await rename_tool.execute(
        folder_path=str(temp_workspace),
        pattern="telemetry_*.txt",
        find_text="temp",
        replace_text="final",
        execute_now=True,
    )
    assert exec_res["status"] == "completed"
    assert exec_res["renamed_count"] == 2
    assert not (temp_workspace / "telemetry_temp1.txt").exists()
    assert (temp_workspace / "telemetry_final1.txt").exists()
    assert (temp_workspace / "telemetry_final2.txt").exists()


# ============================================================================
# 6. Document Generation Tests (.docx, .xlsx, .pptx, .md)
# ============================================================================


@pytest.mark.asyncio
async def test_generate_document_all_types(temp_workspace: Path) -> None:
    gen_tool = GenerateDocumentTool()

    sections = [
        {
            "heading": "Propulsion",
            "content": "Twin ionic thrusters operating at 98% efficiency.",
            "bullets": ["Thrust: 450 kN", "Fuel: Arc micro-cell"],
            "headers": ["Subsystem", "Status"],
            "rows": [["Nozzle", "Calibrated"], ["Intake", "Clear"]],
        }
    ]

    # 1. Markdown
    res_md = await gen_tool.execute(
        doc_type="md",
        filename="status_report.md",
        title="Tactical Status Report",
        sections=sections,
        output_dir=str(temp_workspace),
    )
    assert res_md["status"] == "created"
    md_path = Path(res_md["file_path"])
    assert md_path.exists()
    md_content = md_path.read_text(encoding="utf-8")
    assert "# Tactical Status Report" in md_content
    assert "Twin ionic thrusters" in md_content

    # 2. DOCX
    res_docx = await gen_tool.execute(
        doc_type="docx",
        filename="status_report.docx",
        title="Tactical Status Report DOCX",
        sections=sections,
        output_dir=str(temp_workspace),
    )
    assert res_docx["status"] == "created"
    assert Path(res_docx["file_path"]).exists()

    # 3. XLSX
    res_xlsx = await gen_tool.execute(
        doc_type="xlsx",
        filename="status_report.xlsx",
        title="Telemetry Data",
        sections=sections,
        output_dir=str(temp_workspace),
    )
    assert res_xlsx["status"] == "created"
    assert Path(res_xlsx["file_path"]).exists()

    # 4. PPTX
    res_pptx = await gen_tool.execute(
        doc_type="pptx",
        filename="status_presentation.pptx",
        title="Executive Briefing",
        sections=sections,
        output_dir=str(temp_workspace),
    )
    assert res_pptx["status"] == "created"
    assert Path(res_pptx["file_path"]).exists()

    # Overwrite prevention (auto-numbers without clobbering existing file)
    res_dupe = await gen_tool.execute(
        doc_type="md",
        filename="status_report.md",
        title="Duplicate Attempt",
        sections=sections,
        output_dir=str(temp_workspace),
    )
    assert res_dupe["status"] == "created"
    assert res_dupe["file_name"] == "status_report_1.md"
    assert (temp_workspace / "status_report.md").read_text(encoding="utf-8") == md_content


# ============================================================================
# 7. OCR & Screenshot Tests
# ============================================================================


@pytest.mark.asyncio
async def test_perform_ocr_honest_unavailable_handling(temp_workspace: Path) -> None:
    ocr_tool = PerformOCRTool()
    dummy_img = temp_workspace / "scan.png"
    dummy_img.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR...")

    # Real verification: Tesseract is not installed on this host system
    res = await ocr_tool.execute(image_path=str(dummy_img))
    assert res["status"] == "unavailable"
    assert res["is_installed"] is False
    assert "Tesseract OCR is not installed" in res["error"]


@pytest.mark.asyncio
async def test_screenshot_tool(temp_workspace: Path) -> None:
    tool = ScreenshotTool()

    # Mock ImageGrab.grab to produce a mock image
    from PIL import Image

    mock_img = Image.new("RGB", (100, 100), color="blue")
    with patch("PIL.ImageGrab.grab", return_value=mock_img):
        res = await tool.execute(output_folder=str(temp_workspace))
        assert res["status"] == "captured"
        saved = Path(res["file_path"])
        assert saved.exists()
        assert saved.suffix == ".png"


# ============================================================================
# 8. Local Knowledge Base Indexer & Semantic Search Tests
# ============================================================================


@pytest.mark.asyncio
async def test_knowledge_indexer_indexing_and_fts_search(temp_workspace: Path) -> None:
    # Set up documents in workspace
    docs_dir = temp_workspace / "knowledge_repo"
    docs_dir.mkdir()

    (docs_dir / "stark_ai.txt").write_text(
        "J.A.R.V.I.S. is an artificial intelligence operating system engineered by Tony Stark.",
        encoding="utf-8",
    )
    (docs_dir / "flight_manual.md").write_text(
        "# Repulsor Flight Stabilization\n\nEnsure gyroscopic sensors are aligned with the HUD.",
        encoding="utf-8",
    )
    # Excluded sensitive credentials
    (docs_dir / "secrets.env").write_text("STARK_SECRET=xyz", encoding="utf-8")

    # Run indexer
    idx_res = await knowledge_indexer.index_folder(str(docs_dir))
    assert idx_res["status"] == "completed"
    assert idx_res["files_scanned"] == 2
    assert idx_res["chunks_created"] >= 2
    assert idx_res["skipped_sensitive_or_hidden"] >= 1

    # Search via SearchKnowledgeTool
    search_tool = SearchKnowledgeTool()
    search_res = await search_tool.execute(query="artificial intelligence Stark")
    assert len(search_res) > 0
    match = search_res[0]
    assert "J.A.R.V.I.S." in match["content_excerpt"]
    assert match["file_name"] == "stark_ai.txt"

    # Status telemetry
    status = await knowledge_indexer.get_status()
    assert status["total_chunks"] >= 2
    assert status["indexed_files"] >= 2


@pytest.mark.asyncio
async def test_knowledge_indexer_pause_and_resume() -> None:
    indexer = KnowledgeIndexer()
    assert indexer.is_paused is False
    indexer.pause()
    assert indexer.is_paused is True
    indexer.resume()
    assert indexer.is_paused is False


# ============================================================================
# 9. Phase 6 REST API Endpoints Tests
# ============================================================================


def test_api_knowledge_and_snapshot_endpoints(temp_workspace: Path) -> None:
    from backend.core.config import get_settings

    token = get_settings().security.session_token
    auth_headers = {"Authorization": f"Bearer {token}"}
    client = TestClient(app)

    # 1. GET /knowledge/status
    res_status = client.get("/knowledge/status", headers=auth_headers)
    assert res_status.status_code == 200
    assert "total_chunks" in res_status.json()

    # 2. POST /knowledge/pause & /knowledge/resume
    res_pause = client.post("/knowledge/pause", headers=auth_headers, json={})
    assert res_pause.status_code == 200
    assert res_pause.json()["status"] == "paused"

    res_resume = client.post("/knowledge/resume", headers=auth_headers, json={})
    assert res_resume.status_code == 200
    assert res_resume.json()["status"] == "resumed"

    # 3. POST /knowledge/search
    res_search = client.post(
        "/knowledge/search", headers=auth_headers, json={"query": "Stark", "limit": 3}
    )
    assert res_search.status_code == 200
    assert isinstance(res_search.json(), list)

    # 4. GET /snapshots/list
    res_snaps = client.get("/snapshots/list?limit=10", headers=auth_headers)
    assert res_snaps.status_code == 200
    assert isinstance(res_snaps.json(), list)
