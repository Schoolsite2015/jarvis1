"""Independent post-execution state verifier for JARVIS agent steps."""

from pathlib import Path
from typing import Any

from backend.core.logging import get_logger

logger = get_logger("agent.verifier")


class StepVerifier:
    """Verifies that executed tool actions produced real, observable changes in
    system or disk state.
    """

    async def verify(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
    ) -> tuple[bool, str]:
        """Verify the post-execution state independently.

        Returns (verified: bool, details: str).
        """
        # 1. Base check: did tool execution fail or return an error?
        status = result.get("status", "")
        if status in (
            "error",
            "failed",
            "unauthorized",
            "permission_denied",
            "halted_by_kill_switch",
        ):
            err = result.get("error", result.get("details", "Execution error"))
            return False, f"Tool reported execution failure: {err}"

        # 2. Tool-specific independent verification
        try:
            if tool_name == "create_folder":
                return self._verify_create_folder(arguments, result)

            if tool_name == "generate_document":
                return self._verify_generate_document(arguments, result)

            if tool_name == "copy_file":
                return self._verify_copy_file(arguments, result)

            if tool_name == "move_file":
                return self._verify_move_file(arguments, result)

            if tool_name == "safe_delete":
                return self._verify_safe_delete(arguments, result)

            if tool_name == "bulk_rename":
                return self._verify_bulk_rename(arguments, result)

            if tool_name == "create_task":
                return await self._verify_create_task(arguments, result)

            if tool_name == "page_monitor":
                return await self._verify_page_monitor(arguments, result)

            if tool_name == "deep_research":
                return self._verify_deep_research(arguments, result)

            if tool_name == "web_search":
                return self._verify_search(result)

            if tool_name == "fetch_web_page":
                if status == "success" and "text" in result:
                    return True, f"Web page verified fetched ({len(result['text'])} chars)."
                if status in ("paywall_detected", "restricted", "error"):
                    return True, f"Web fetcher gracefully caught restriction: {status}"
                return False, f"Unexpected web fetcher result: {result}"

            if tool_name in ("summarize_web_page", "summarize_page"):
                if status == "success" and result.get("summary"):
                    return True, "Summary generated with key takeaways."
                return False, "Page summary missing or incomplete."

            if tool_name in ("summarize_youtube_video", "youtube_transcript"):
                if status in ("success", "unavailable", "invalid_url"):
                    return True, f"YouTube transcript processing verified (status: {status})."
                return False, "YouTube transcript processing returned unrecognized state."

            # Read-only T0/T1 inspection tools
            if tool_name in (
                "search_files",
                "read_document",
                "find_duplicates",
                "search_knowledge",
                "get_current_time",
                "current_time",
                "get_system_info",
                "system_info",
                "list_running_processes",
                "list_processes",
                "get_weather",
                "weather",
                "system_volume",
                "clipboard",
                "get_capabilities",
                "list_tasks",
                "update_task",
            ):
                return True, f"Read-only tool '{tool_name}' verified result returned."

            # Default fallback verification
            if "error" not in result:
                return True, f"Independent check passed for '{tool_name}'."
            return False, f"Result contains error: {result.get('error')}"

        except Exception as exc:
            logger.warning("Verification check threw exception for %s: %s", tool_name, exc)
            return False, f"Verification threw unexpected exception: {exc}"

    def _verify_create_folder(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        path_str = (
            result.get("folder_path")
            or result.get("path")
            or arguments.get("folder_path")
            or (
                str(Path(arguments["parent_path"]) / arguments["folder_name"])
                if arguments.get("parent_path") and arguments.get("folder_name")
                else None
            )
        )
        if not path_str:
            return False, "No folder path provided in arguments or result."
        folder = Path(path_str)
        if folder.exists() and folder.is_dir():
            return True, f"Verified folder exists at '{folder}'."
        return False, f"Folder does NOT exist on disk at '{folder}'."

    def _verify_generate_document(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        file_path_str = result.get("file_path") or result.get("saved_path")
        if not file_path_str:
            return False, "generate_document returned no file_path."
        target = Path(file_path_str)
        if target.is_file() and target.stat().st_size > 0:
            return True, f"Verified generated document exists ({target.stat().st_size} bytes)."
        return False, f"Generated file not found or 0 bytes: '{target}'."

    def _verify_copy_file(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        dst_str = arguments.get("destination_path") or result.get("destination")
        if not dst_str:
            return False, "Missing destination path."
        dst = Path(dst_str)
        if dst.is_file() and dst.stat().st_size > 0:
            return True, f"Verified copied file exists at '{dst}'."
        return False, f"Copied file does NOT exist at '{dst}'."

    def _verify_move_file(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        src_str = arguments.get("source_path")
        dst_str = arguments.get("destination_path")
        if not src_str or not dst_str:
            return False, "Missing source or destination path."
        src, dst = Path(src_str), Path(dst_str)
        if dst.is_file() and not src.exists():
            return True, f"Verified file moved from '{src}' to '{dst}'."
        return (
            False,
            f"Move verification failed: dst_exists={dst.exists()}, src_exists={src.exists()}.",
        )

    def _verify_safe_delete(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        file_path_str = arguments.get("file_path")
        if not file_path_str:
            return False, "Missing file_path argument."
        target = Path(file_path_str)
        if not target.exists():
            return True, f"Verified file was safely removed from '{target}'."
        return False, f"Target file still exists on disk: '{target}'."

    def _verify_bulk_rename(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        if result.get("dry_run", False):
            return True, "Dry-run preview verified (no disk modifications expected)."
        renamed = result.get("renamed", [])
        if not renamed:
            return True, "Bulk rename executed with zero matching items."
        # Verify first renamed destination exists
        sample = renamed[0]
        if Path(sample["to"]).exists():
            return True, f"Verified renamed files on disk (sample: '{sample['to']}')."
        return False, f"Expected renamed file does not exist: '{sample['to']}'."

    async def _verify_create_task(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        task_id = result.get("task_id") or (result.get("task") or {}).get("id")
        if not task_id:
            return False, "No task_id returned by create_task."
        from backend.storage.database import db_manager

        row = await db_manager.fetch_one("SELECT id, title FROM tasks WHERE id = ?;", (task_id,))
        if row:
            return True, f"Verified task '{row['title']}' persisted in database."
        return False, f"Task '{task_id}' not found in database."

    async def _verify_page_monitor(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        action = arguments.get("action", "")
        url = arguments.get("url", "")
        from backend.storage.database import db_manager

        if action == "add":
            row = await db_manager.fetch_one("SELECT id FROM page_monitors WHERE url = ?;", (url,))
            if row:
                return True, f"Verified page monitor active for '{url}'."
            return False, f"Page monitor for '{url}' not found in database."
        if action == "remove":
            row = await db_manager.fetch_one("SELECT id FROM page_monitors WHERE url = ?;", (url,))
            if not row:
                return True, f"Verified page monitor removed for '{url}'."
            return False, f"Page monitor for '{url}' still exists in database."
        return True, "Page monitor check action verified."

    def _verify_deep_research(
        self, arguments: dict[str, Any], result: dict[str, Any]
    ) -> tuple[bool, str]:
        if result.get("status") != "completed":
            return False, f"Deep research did not complete: {result.get('status')}"
        if not result.get("report_markdown"):
            return False, "Deep research produced empty report markdown."
        saved_path = result.get("saved_file_path")
        if saved_path and not Path(saved_path).is_file():
            return False, f"Saved report file does not exist at '{saved_path}'."
        return True, f"Deep research verified ({result.get('sources_count', 0)} sources cited)."

    def _verify_search(self, result: dict[str, Any]) -> tuple[bool, str]:
        results = result.get("results") or result.get("citations")
        if isinstance(results, list):
            return True, f"Search verified: returned {len(results)} items."
        if result.get("searched"):
            return True, "Search query completed and synthesized answer."
        return False, "Search result does not contain 'results' or 'citations' list."


step_verifier = StepVerifier()
