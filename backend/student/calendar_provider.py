"""Abstract Calendar Provider interface and RFC 5545 iCalendar (ICS) provider.

Allows importing and exporting schedules and deadlines without coupling to Google Calendar OAuth.
"""

import re
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime

from backend.core.logging import get_logger

logger = get_logger("student.calendar")


class CalendarEvent:
    """Represents a normalized calendar event."""

    def __init__(
        self,
        uid: str,
        title: str,
        start_time: str,
        end_time: str | None = None,
        description: str = "",
        location: str = "",
    ) -> None:
        self.uid = uid
        self.title = title
        self.start_time = start_time
        self.end_time = end_time or start_time
        self.description = description
        self.location = location

    def to_dict(self) -> dict[str, str]:
        return {
            "uid": self.uid,
            "title": self.title,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "description": self.description,
            "location": self.location,
        }


class CalendarProvider(ABC):
    """Abstract interface for calendar integrations (ICS, local storage, future Google OAuth)."""

    @abstractmethod
    async def get_events(self, start_date: str, end_date: str) -> list[CalendarEvent]:
        """Fetch calendar events within a date range."""
        pass

    @abstractmethod
    async def create_event(self, event: CalendarEvent) -> str:
        """Create a new event in the calendar."""
        pass


class IcsCalendarProvider(CalendarProvider):
    """RFC 5545 compliant iCalendar (.ics) import and export provider."""

    async def get_events(self, start_date: str, end_date: str) -> list[CalendarEvent]:
        """In-memory ICS provider query."""
        return []

    async def create_event(self, event: CalendarEvent) -> str:
        """Create event UID."""
        return event.uid

    def export_to_ics(self, events: list[CalendarEvent]) -> str:
        """Convert a list of CalendarEvent objects into an RFC 5545 compliant VCALENDAR string."""
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//JARVIS AI//Student Life Calendar 1.0//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
        ]

        def _fmt_ics_time(iso_str: str) -> str:
            # Clean ISO string to UTC ICS format YYYYMMDDTHHMMSSZ
            try:
                dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(UTC)
                return dt.strftime("%Y%m%dT%H%M%SZ")
            except Exception:
                return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

        now_str = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

        for ev in events:
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:{ev.uid}",
                    f"DTSTAMP:{now_str}",
                    f"DTSTART:{_fmt_ics_time(ev.start_time)}",
                    f"DTEND:{_fmt_ics_time(ev.end_time)}",
                    f"SUMMARY:{self._escape_text(ev.title)}",
                    f"DESCRIPTION:{self._escape_text(ev.description)}",
                ]
            )
            if ev.location:
                lines.append(f"LOCATION:{self._escape_text(ev.location)}")
            lines.append("END:VEVENT")

        lines.append("END:VCALENDAR")
        return "\r\n".join(lines) + "\r\n"

    def import_from_ics(self, ics_content: str) -> list[CalendarEvent]:
        """Parse an RFC 5545 iCalendar string into normalized CalendarEvent instances."""
        events: list[CalendarEvent] = []
        raw_events = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", ics_content, re.DOTALL | re.IGNORECASE)

        for block in raw_events:
            uid_match = re.search(r"UID:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            summary_match = re.search(r"SUMMARY:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            start_match = re.search(r"DTSTART(?:;.*?)?:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            end_match = re.search(r"DTEND(?:;.*?)?:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            desc_match = re.search(r"DESCRIPTION:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)

            uid = uid_match.group(1).strip() if uid_match else f"ics-{uuid.uuid4().hex[:8]}"
            title = self._unescape_text(summary_match.group(1).strip()) if summary_match else "Imported Event"
            start_raw = start_match.group(1).strip() if start_match else datetime.now(UTC).isoformat()
            end_raw = end_match.group(1).strip() if end_match else start_raw
            desc = self._unescape_text(desc_match.group(1).strip()) if desc_match else ""

            # Parse ICS time format YYYYMMDDTHHMMSSZ or YYYYMMDD
            start_iso = self._parse_ics_date(start_raw)
            end_iso = self._parse_ics_date(end_raw)

            events.append(
                CalendarEvent(
                    uid=uid,
                    title=title,
                    start_time=start_iso,
                    end_time=end_iso,
                    description=desc,
                )
            )

        return events

    def _parse_ics_date(self, val: str) -> str:
        """Parse ICS date format into standard ISO 8601 string."""
        val = val.strip()
        try:
            if "T" in val:
                # 20261021T180000Z or without Z
                clean = val.replace("Z", "")
                dt = datetime.strptime(clean, "%Y%m%dT%H%M%S")
                return dt.replace(tzinfo=UTC).isoformat()
            if len(val) == 8 and val.isdigit():
                # All day date 20261021
                dt = datetime.strptime(val, "%Y%m%d")
                return dt.replace(tzinfo=UTC).isoformat()
        except Exception:
            pass
        return datetime.now(UTC).isoformat()

    def _escape_text(self, text: str) -> str:
        return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    def _unescape_text(self, text: str) -> str:
        return text.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


ics_provider = IcsCalendarProvider()
