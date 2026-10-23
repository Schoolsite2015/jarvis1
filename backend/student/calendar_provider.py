"""Abstract Calendar Provider interface and RFC 5545 iCalendar (ICS) provider.

Allows importing and exporting schedules and deadlines without coupling to Google Calendar OAuth.
"""

import re
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Any

from backend.core.logging import get_logger
from backend.security.taint import (
    escape_injection_payloads,
    neutralize_untrusted_content,
    taint_tracker,
)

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
        is_untrusted: bool = False,
    ) -> None:
        self.uid = uid
        self.title = title
        self.start_time = start_time
        self.end_time = end_time or start_time
        self.description = description
        self.location = location
        self.is_untrusted = is_untrusted

    def to_dict(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "title": self.title,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "description": self.description,
            "location": self.location,
            "is_untrusted": self.is_untrusted,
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

    MAX_SIZE_BYTES: int = 512 * 1024  # 512 KB
    MAX_EVENTS_COUNT: int = 200

    def _strip_control_characters(self, text: str) -> str:
        """Remove ASCII control characters except tab, newline, and carriage return."""
        return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    def import_from_ics(
        self, ics_content: str, turn_id: str = "current_turn"
    ) -> list[CalendarEvent]:
        """Parse an RFC 5545 iCalendar string into normalized CalendarEvent instances.

        Enforces strict size limits, event count caps, strips control characters,
        neutralizes prompt-injection payloads, and marks external data as tainted.
        """
        raw_bytes = ics_content.encode("utf-8")
        if len(raw_bytes) > self.MAX_SIZE_BYTES:
            raise ValueError(
                f"ICS content exceeds maximum allowed size of {self.MAX_SIZE_BYTES} bytes (received {len(raw_bytes)})"
            )

        events: list[CalendarEvent] = []
        raw_events = re.findall(
            r"BEGIN:VEVENT(.*?)END:VEVENT", ics_content, re.DOTALL | re.IGNORECASE
        )

        if len(raw_events) > self.MAX_EVENTS_COUNT:
            raise ValueError(
                f"ICS content exceeds maximum allowed limit of {self.MAX_EVENTS_COUNT} events (found {len(raw_events)})"
            )

        for block in raw_events:
            uid_match = re.search(r"UID:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            summary_match = re.search(r"SUMMARY:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            start_match = re.search(r"DTSTART(?:;.*?)?:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            end_match = re.search(r"DTEND(?:;.*?)?:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            desc_match = re.search(r"DESCRIPTION:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)
            loc_match = re.search(r"LOCATION:(.*?)(?:\r?\n|$)", block, re.IGNORECASE)

            raw_uid = uid_match.group(1).strip() if uid_match else f"ics-{uuid.uuid4().hex[:8]}"
            raw_title = (
                self._unescape_text(summary_match.group(1).strip())
                if summary_match
                else "Imported Event"
            )
            raw_desc = self._unescape_text(desc_match.group(1).strip()) if desc_match else ""
            raw_loc = self._unescape_text(loc_match.group(1).strip()) if loc_match else ""

            uid = self._strip_control_characters(raw_uid)
            clean_title = self._strip_control_characters(raw_title)
            clean_desc = self._strip_control_characters(raw_desc)
            clean_loc = self._strip_control_characters(raw_loc)

            # Neutralize potential tool-calls or prompt injections in external calendar strings
            safe_title = escape_injection_payloads(
                neutralize_untrusted_content(clean_title, source="ics_import")
            )
            safe_desc = escape_injection_payloads(
                neutralize_untrusted_content(clean_desc, source="ics_import")
            )
            safe_loc = escape_injection_payloads(
                neutralize_untrusted_content(clean_loc, source="ics_import")
            )

            start_raw = (
                start_match.group(1).strip() if start_match else datetime.now(UTC).isoformat()
            )
            end_raw = end_match.group(1).strip() if end_match else start_raw

            start_iso = self._parse_ics_date(start_raw)
            end_iso = self._parse_ics_date(end_raw)

            events.append(
                CalendarEvent(
                    uid=uid,
                    title=safe_title,
                    start_time=start_iso,
                    end_time=end_iso,
                    description=safe_desc,
                    location=safe_loc,
                    is_untrusted=True,
                )
            )

        if events:
            taint_tracker.mark_turn_tainted(
                source="ics_import",
                reason=f"Imported {len(events)} untrusted calendar events from external ICS",
                turn_id=turn_id,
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
        return (
            text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
        )

    def _unescape_text(self, text: str) -> str:
        return (
            text.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
        )


ics_provider = IcsCalendarProvider()
