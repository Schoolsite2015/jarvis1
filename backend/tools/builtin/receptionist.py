"""Owner availability, always protected by an exact T2 confirmation ticket."""

import math
import re
from datetime import datetime, timedelta
from typing import Any

from backend.receptionist.storage import STATES, reception_store
from backend.security.permissions import PermissionTier
from backend.tools.base import BaseTool


def availability_command(text: str) -> dict[str, Any] | None:
    clean = (
        re.sub(r"^(?:(?:hey|please)\s+)?jarvis[,\s:]+", "", text.strip(), flags=re.I)
        .lower()
        .strip(" .!?")
    )
    clean = clean.replace("i'm", "i am").replace("i’m", "i am")
    states = {
        "available": "available",
        "busy": "busy",
        "in a meeting": "meeting",
        "studying": "studying",
        "sleeping": "sleeping",
        "away": "away",
    }
    match = re.fullmatch(
        r"i am (available|busy|in a meeting|studying|sleeping|away)(?: now| for (\d+|one|two|three|four|five|six|eight|twelve) (minutes?|hours?))?",
        clean,
    )
    if match:
        until: float | None = None
        if match[2]:
            numbers = {
                "one": 1,
                "two": 2,
                "three": 3,
                "four": 4,
                "five": 5,
                "six": 6,
                "eight": 8,
                "twelve": 12,
            }
            count = int(match[2]) if match[2].isdigit() else numbers[match[2]]
            seconds = count * (3600 if match[3].startswith("hour") else 60)
            if not 60 <= seconds <= 86400:
                return None
            until = (datetime.now().astimezone() + timedelta(seconds=seconds)).timestamp()
        return {"state": states[match[1]], "until_at": until, "note": ""}
    match = re.fullmatch(r"(?:don't|dont|do not) disturb me until (\d{1,2})\s*(am|pm)", clean)
    if match and 1 <= int(match[1]) <= 12:
        now = datetime.now().astimezone()
        hour = int(match[1]) % 12 + (12 if match[2] == "pm" else 0)
        until_time = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if until_time <= now:
            until_time += timedelta(days=1)
        return {"state": "sleeping", "until_at": until_time.timestamp(), "note": ""}
    return None


class AvailabilityTool(BaseTool):
    name = "set_receptionist_availability"
    description = "Change the owner's explicitly stated availability for the call receptionist. Requires exact approval."
    tier = PermissionTier.T2
    require_exact_approval = True
    parameters_schema = {
        "type": "object",
        "properties": {
            "state": {"type": "string", "enum": sorted(STATES)},
            "until_at": {"type": ["number", "null"]},
            "note": {"type": "string"},
        },
        "required": ["state"],
    }
    redacted_parameters = frozenset({"note"})

    async def dry_run(self, **kwargs: Any) -> dict[str, Any]:
        state = kwargs.get("state")
        until = kwargs.get("until_at")
        if (
            state not in STATES
            or not isinstance(kwargs.get("note", ""), str)
            or len(kwargs.get("note", "")) > 160
        ):
            raise ValueError("Invalid availability state or note")
        if until is not None and (
            not isinstance(until, (int, float))
            or not math.isfinite(until)
            or not datetime.now().timestamp() < until <= datetime.now().timestamp() + 86400
        ):
            raise ValueError("Availability expiry must be in the future")
        return {
            "description": "Change receptionist availability; no call, forwarding or OS Do Not Disturb setting is changed",
            "state": state,
            "until_local": datetime.fromtimestamp(until).astimezone().isoformat()
            if until
            else "until changed",
            "public_disclosure": "available, unavailable, or unknown only; private status/note not disclosed",
        }

    async def execute(
        self, state: str = "unknown", until_at: float | None = None, note: str = "", **kwargs: Any
    ) -> Any:
        return await reception_store.set_availability(state, until_at, note)
