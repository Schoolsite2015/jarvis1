"""Explicit local read commands. Values always come from real tool execution."""

import re
from typing import Any

from backend.core.config import get_settings
from backend.security.permissions import AutonomyLevel
from backend.tools.executor import tool_executor


async def run_local_command(text: str, turn_id: str) -> tuple[str, dict[str, Any]] | None:
    command = re.sub(r"[?!.,'’]", "", text.lower()).strip()
    command = re.sub(r"^(?:hey |please )?jarvis\s+", "", command)
    arguments: dict[str, Any] = {}
    reminder = re.fullmatch(r"(?:please\s+)?remind me in (\d+)\s+(seconds?|minutes?|hours?)\s+to\s+(.{1,200})", text.strip(), re.IGNORECASE)
    if command in {"what time is it", "whats the time", "what is the time", "time", "what is todays date", "what day is it", "todays date"}:
        tool = "get_current_time"
    elif command in {"system status", "system overview", "check my computer", "whats happening on my computer", "what is happening on my computer", "how is my computer doing", "computer status"}:
        tool = "get_system_info"
    elif reminder:
        tool = "schedule_reminder"
        multiplier = {"second": 1, "minute": 60, "hour": 3600}[reminder[2].lower().rstrip("s")]
        arguments = {"message": reminder[3], "delay_seconds": int(reminder[1]) * multiplier}
    else:
        return None
    settings = get_settings()
    result = await tool_executor.execute_tool(
        tool, arguments, autonomy_level=AutonomyLevel(settings.security.autonomy_level),
        is_kill_switch_active=settings.security.kill_switch_active,
        turn_id=turn_id, caller="local_assistant",
    )
    if result.requires_confirmation:
        return "This action is waiting for your approval. Review the confirmation card to continue.", result.model_dump(mode="json")
    if not result.success:
        return f"That action is unavailable: {result.error or 'permission denied'}.", result.model_dump(mode="json")
    data = result.output
    if tool == "get_current_time":
        reply = f"It is {data['formatted']} ({data['timezone']})."
    elif tool == "schedule_reminder":
        reply = f"Reminder saved: {data['message']}. Due in {data['delay_seconds']} seconds. It will notify you while JARVIS is running; missed reminders recover on the next launch."
    else:
        reply = (f"Your CPU is at {data['cpu']['usage_percent']}%. "
                 f"Memory usage is {data['memory']['used_gb']} of {data['memory']['total_gb']} GB "
                 f"({data['memory']['percent']}%). "
                 f"Your system drive is {data['disk']['percent']}% full.")
    return reply, result.model_dump(mode="json")
