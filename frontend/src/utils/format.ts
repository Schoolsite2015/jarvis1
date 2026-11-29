/**
 * Display-only humanization helpers (never alters stored values).
 * All calendar dates format in Asia/Kolkata per workspace requirement.
 */

const KOLKATA_TZ = "Asia/Kolkata";

function kolkataDayKey(date: Date): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: KOLKATA_TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(date);
}

export function parseTimestamp(raw?: string | number | null): Date | null {
  if (raw === null || raw === undefined || raw === "") return null;
  if (typeof raw === "number") {
    const ms = raw < 1e12 ? raw * 1000 : raw;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  const d = new Date(raw);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** Format timestamp cleanly in Asia/Kolkata, e.g. `26 Oct, 6:56 AM`. */
export function formatKolkataAbsolute(raw?: string | number | null): string {
  const date = parseTimestamp(raw);
  if (!date) return raw ? String(raw) : "Not set";
  const day = new Intl.DateTimeFormat("en-IN", { timeZone: KOLKATA_TZ, day: "numeric" }).format(date);
  const month = new Intl.DateTimeFormat("en-IN", { timeZone: KOLKATA_TZ, month: "short" }).format(date);
  const time = new Intl.DateTimeFormat("en-US", {
    timeZone: KOLKATA_TZ,
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(date);
  return `${day} ${month}, ${time}`;
}

/** Relative Today / Yesterday label in Asia/Kolkata, else `26 Oct, 6:56 AM`. */
export function formatKolkataRelative(raw?: string | number | null, now: Date = new Date()): string {
  const date = parseTimestamp(raw);
  if (!date) return raw ? String(raw) : "Not set";
  const time = new Intl.DateTimeFormat("en-US", {
    timeZone: KOLKATA_TZ,
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  }).format(date);

  const key = kolkataDayKey(date);
  const todayKey = kolkataDayKey(now);
  const yesterday = new Date(now.getTime() - 86_400_000);
  const yesterdayKey = kolkataDayKey(yesterday);

  if (key === todayKey) return `Today, ${time}`;
  if (key === yesterdayKey) return `Yesterday, ${time}`;
  return formatKolkataAbsolute(date.toISOString());
}

/** Group key for Activity / Audit lists: `Today`, `Yesterday`, or `26 Oct 2026`. */
export function formatKolkataDayHeading(raw?: string | number | null, now: Date = new Date()): string {
  const date = parseTimestamp(raw);
  if (!date) return "Unknown date";
  const key = kolkataDayKey(date);
  const todayKey = kolkataDayKey(now);
  const yesterdayKey = kolkataDayKey(new Date(now.getTime() - 86_400_000));
  if (key === todayKey) return "Today";
  if (key === yesterdayKey) return "Yesterday";
  return new Intl.DateTimeFormat("en-IN", {
    timeZone: KOLKATA_TZ,
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

export function formatScheduleType(kind?: string): string {
  const map: Record<string, string> = {
    once: "One-time",
    interval: "Interval",
    cron: "Recurring",
    reminder: "Reminder",
    timer: "Timer",
    alarm: "Alarm",
    routine: "Routine",
  };
  if (!kind) return "Schedule";
  return map[kind.toLowerCase()] || kind.charAt(0).toUpperCase() + kind.slice(1);
}

export function formatRunCount(count?: number | null): string {
  if (!count || count <= 0) return "Never run";
  if (count === 1) return "Ran once";
  return `Ran ${count} times`;
}

export function formatSentenceCaseTag(tag?: string | null): string {
  if (!tag) return "General";
  const clean = tag.replace(/[_-]+/g, " ").trim().toLowerCase();
  return clean.charAt(0).toUpperCase() + clean.slice(1);
}
