"""Explicit local read commands. Values always come from real tool execution."""

import re
from typing import Any

from backend.core.config import get_settings
from backend.security.permissions import AutonomyLevel
from backend.storage.memories import SensitiveDataRefusalError
from backend.tools.executor import tool_executor


async def run_local_command(text: str, turn_id: str) -> tuple[str, dict[str, Any]] | None:
    from backend.forms.commands import form_command

    if form := form_command(text, turn_id):
        return form
    from backend.receptionist.brief import brief_command
    from backend.receptionist.storage import reception_store

    if parsed_brief := brief_command(text):
        saved_brief = await reception_store.set_brief(parsed_brief)
        return (
            f"Call brief updated immediately (status: {saved_brief.availability_status}"
            + (f", until {saved_brief.until_when}" if saved_brief.until_when else "")
            + "). The receptionist will use it right away.",
            {
                "tool_name": "set_receptionist_call_brief",
                "success": True,
                "output": saved_brief.model_dump(),
            },
        )
    command = re.sub(r"[?!.,'’]", "", text.lower()).strip()
    command = re.sub(r"^(?:hey |please )?jarvis\s+", "", command)
    arguments: dict[str, Any] = {}
    from backend.tools.builtin.receptionist import availability_command

    availability = availability_command(text)
    memory_text = re.sub(r"^(?:(?:hey|please)\s+)?jarvis[,\s:]+", "", text.strip(), flags=re.IGNORECASE)
    remember = re.fullmatch(r"(?:please\s+)?remember(?: that)?\s+(.{1,1000})", memory_text, re.IGNORECASE)
    recall = re.fullmatch(r"(?:what do you remember about|what is my|recall my|recall)\s+(.{1,200})[?]?", memory_text, re.IGNORECASE)
    document = re.fullmatch(r"(?:find|show) my\s+(.{1,200})", memory_text, re.IGNORECASE)
    document_search = re.fullmatch(r"search (?:my |indexed )?documents for\s+(.{1,200})", memory_text, re.IGNORECASE)
    reminder = re.fullmatch(r"(?:please\s+)?remind me in (\d+)\s+(seconds?|minutes?|hours?)\s+to\s+(.{1,200})", text.strip(), re.IGNORECASE)
    if availability:
        tool = "set_receptionist_availability"
        arguments = availability
    elif command in {"what time is it", "whats the time", "what is the time", "time", "what is todays date", "what day is it", "todays date"}:
        tool = "get_current_time"
    elif command in {"system status", "system overview", "check my computer", "whats happening on my computer", "what is happening on my computer", "how is my computer doing", "computer status"}:
        tool = "get_system_info"
    elif reminder:
        tool = "schedule_reminder"
        multiplier = {"second": 1, "minute": 60, "hour": 3600}[reminder[2].lower().rstrip("s")]
        arguments = {"message": reminder[3], "delay_seconds": int(reminder[1]) * multiplier}
    elif remember:
        tool = "remember_memory"
        arguments = {"content": remember[1], "category": "general"}
    elif recall:
        tool = "recall_memory"
        arguments = {"query": recall[1]}
    elif document_search:
        tool = "search_indexed_documents"
        arguments = {"query": document_search[1]}
    elif document and re.search(r"\b(?:marksheet|certificates?|documents?)\b", document[1], re.IGNORECASE):
        tool = "find_library_document"
        arguments = {"query": re.sub(r"\b(?:saved|documents?)\b", "", document[1], flags=re.IGNORECASE).strip()}
    else:
        return None
    settings = get_settings()
    try:
        result = await tool_executor.execute_tool(
            tool, arguments, autonomy_level=AutonomyLevel(settings.security.autonomy_level),
            is_kill_switch_active=settings.security.kill_switch_active,
            turn_id=turn_id, caller="local_assistant",
        )
    except (ValueError, LookupError) as exc:
        return f"That information was not saved: {exc}", {
            "tool_name": tool, "success": False, "error": str(exc),
            "sensitive_input_refused": isinstance(exc, SensitiveDataRefusalError),
        }
    if result.requires_confirmation:
        return "This action is waiting for your approval. Review the confirmation card to continue.", result.model_dump(mode="json")
    if not result.success:
        return f"That action is unavailable: {result.error or 'permission denied'}.", result.model_dump(mode="json")
    data = result.output
    if tool == "set_receptionist_availability":
        reply = f"Receptionist availability saved: {data['state']}. Only the public available/unavailable/unknown state is shared with callers."
    elif tool == "get_current_time":
        reply = f"It is {data['formatted']} ({data['timezone']})."
    elif tool == "schedule_reminder":
        reply = f"Reminder saved: {data['message']}. Due in {data['delay_seconds']} seconds. It will notify you while JARVIS is running; missed reminders recover on the next launch."
    elif tool == "remember_memory":
        reply = "Saved your approved memory in local storage."
    elif tool == "recall_memory":
        reply = "Saved memory facts (user-entered data):\n" + "\n".join(item["content"] for item in data["memories"]) if data["memories"] else "I found no active approved memories matching that query."
    elif tool == "find_library_document":
        reply = "Selected document catalog matches:\n" + "\n".join(f"{item['title']} [{item['category']}] — {item['source_path']}" for item in data["documents"]) if data["documents"] else "No matching document is in your selected catalog. Add it in Memory Center; I have not scanned your computer."
    elif tool == "search_indexed_documents":
        from backend.security.taint import DOCUMENT_RESULT_MARKER, neutralize_untrusted_content

        reply = DOCUMENT_RESULT_MARKER + "\n" + "\n\n".join(
            f"{item['title']} — {item['location']}\n{neutralize_untrusted_content(item['excerpt'])}" for item in data["results"]
        ) if data["results"] else "No matching text in your approved, currently verified document index."
        if data["excluded_sources"]:
            reply += "\nChanged or unavailable sources were excluded. Verify or reindex them in Memory Center."
    else:
        disk_percent = data["disk"].get("percent")
        disk_text = (
            f"Your system drive is {disk_percent}% full."
            if disk_percent is not None
            else "Disk capacity is unavailable."
        )
        reply = (f"Your CPU is at {data['cpu']['usage_percent']}%. "
                 f"Memory usage is {data['memory']['used_gb']} of {data['memory']['total_gb']} GB "
                 f"({data['memory']['percent']}%). "
                 f"{disk_text}")
    return reply, result.model_dump(mode="json")
