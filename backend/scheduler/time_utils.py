"""Timezone and schedule calculation utilities for the JARVIS autonomous scheduler.

Provides DST-safe recurrence calculations and standard 5-field cron parsing
using Python standard library zoneinfo and datetime.
"""

import zoneinfo
from datetime import UTC, datetime, timedelta

DEFAULT_TIMEZONE = "Asia/Kolkata"


def get_timezone(tz_name: str | None = None) -> zoneinfo.ZoneInfo:
    """Safely resolve ZoneInfo, falling back to Asia/Kolkata on invalid string."""
    name = tz_name or DEFAULT_TIMEZONE
    try:
        return zoneinfo.ZoneInfo(name)
    except Exception:
        return zoneinfo.ZoneInfo(DEFAULT_TIMEZONE)


def now_utc() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def now_in_tz(tz_name: str | None = None) -> datetime:
    """Return current datetime localized in target timezone."""
    tz = get_timezone(tz_name)
    return datetime.now(tz)


def parse_iso_datetime(iso_str: str, tz_name: str | None = None) -> datetime:
    """Parse an ISO format timestamp and ensure it has timezone info."""
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        tz = get_timezone(tz_name)
        dt = dt.replace(tzinfo=tz)
    return dt


def _matches_cron_field(val: int, expr: str, min_val: int, max_val: int) -> bool:
    """Check if an integer value matches a cron field component."""
    expr = expr.strip()
    if expr == "*":
        return True

    # Step: */5 or 1-30/5
    if "/" in expr:
        parts = expr.split("/", 1)
        step = int(parts[1])
        base_range = parts[0]
        if base_range == "*":
            return (val - min_val) % step == 0
        if "-" in base_range:
            start_str, end_str = base_range.split("-", 1)
            start, end = int(start_str), int(end_str)
            return start <= val <= end and (val - start) % step == 0
        return False

    # Comma-separated list: 1,3,5
    if "," in expr:
        return any(_matches_cron_field(val, sub, min_val, max_val) for sub in expr.split(","))

    # Range: 10-15
    if "-" in expr:
        start_str, end_str = expr.split("-", 1)
        return int(start_str) <= val <= int(end_str)

    # Specific integer
    return val == int(expr)


def calculate_next_cron_run(
    cron_expr: str,
    from_time: datetime | None = None,
    tz_name: str | None = None,
) -> datetime | None:
    """Calculate the next matching occurrence for a standard 5-field cron expression.

    Fields: minute (0-59), hour (0-23), day of month (1-31), month (1-12), day of week (0-6, Mon=0).
    DST-safe and localized to tz_name (default Asia/Kolkata).
    """
    tz = get_timezone(tz_name)
    curr = from_time.astimezone(tz) if from_time else datetime.now(tz)
    # Start looking from the next full minute
    curr = curr.replace(second=0, microsecond=0) + timedelta(minutes=1)

    fields = cron_expr.strip().split()
    if len(fields) != 5:
        raise ValueError(f"Invalid cron expression '{cron_expr}'. Expected 5 fields.")

    min_expr, hr_expr, dom_expr, mon_expr, dow_expr = fields

    # Search forward up to 366 days (527,040 minutes)
    for _ in range(527040):
        # 1. Month check
        if not _matches_cron_field(curr.month, mon_expr, 1, 12):
            # Advance to first day of next month
            if curr.month == 12:
                curr = curr.replace(year=curr.year + 1, month=1, day=1, hour=0, minute=0)
            else:
                curr = curr.replace(month=curr.month + 1, day=1, hour=0, minute=0)
            continue

        # 2. Day of month & day of week check
        dow = curr.weekday()  # Monday is 0
        # standard cron 0-6 where 0 can be Sun or Mon; we treat 0=Mon..6=Sun
        dom_match = _matches_cron_field(curr.day, dom_expr, 1, 31)
        dow_match = _matches_cron_field(dow, dow_expr, 0, 6)

        if not (dom_match and dow_match):
            # Advance to next day at midnight
            curr = (curr + timedelta(days=1)).replace(hour=0, minute=0)
            continue

        # 3. Hour check
        if not _matches_cron_field(curr.hour, hr_expr, 0, 23):
            # Advance to next hour at minute 0
            curr = (curr + timedelta(hours=1)).replace(minute=0)
            continue

        # 4. Minute check
        if not _matches_cron_field(curr.minute, min_expr, 0, 59):
            curr = curr + timedelta(minutes=1)
            continue

        # All matched!
        return curr

    return None


def calculate_next_run(
    schedule_type: str,
    schedule_expr: str,
    from_time: datetime | None = None,
    tz_name: str | None = None,
) -> datetime | None:
    """Calculate the next execution timestamp based on schedule type."""
    tz = get_timezone(tz_name)
    now_dt = from_time.astimezone(tz) if from_time else datetime.now(tz)

    if schedule_type == "once":
        target = parse_iso_datetime(schedule_expr, tz_name).astimezone(tz)
        return target if target > now_dt else None

    if schedule_type == "interval":
        try:
            seconds = int(schedule_expr)
            if seconds <= 0:
                return None
            return now_dt + timedelta(seconds=seconds)
        except ValueError:
            return None

    if schedule_type == "cron":
        return calculate_next_cron_run(schedule_expr, from_time=now_dt, tz_name=tz_name)

    return None
