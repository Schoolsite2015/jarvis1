"""Natural language intent and slot extraction supporting English and Hinglish commands.

Converts freeform voice/text commands into structured ExtractedSlots with
deterministic pattern resolution and local LLM fallback validation.
"""

import re

from backend.core.logging import get_logger
from backend.operator.models import ExtractedSlots, OperatorAction

logger = get_logger("operator.slots")


def extract_slots(text: str) -> ExtractedSlots:
    """Parse a user prompt (English or Hinglish) into structured action and slots."""
    raw = text.strip()

    # Strip any leading wake-word / greeting prefix (e.g. "Hey JARVIS", "OK JARVIS", "JARVIS", "Sun JARVIS")
    cleaned = re.sub(
        r"^(hey\s+jarvis|ok\s+jarvis|okay\s+jarvis|hello\s+jarvis|hi\s+jarvis|jarvis|sun\s+jarvis|arre\s+jarvis|bhai\s+jarvis|listen\s+jarvis|yo\s+jarvis)[,\s:]*",
        "",
        raw,
        flags=re.IGNORECASE,
    ).strip()
    if cleaned:
        raw = cleaned
    norm = raw.lower()

    # Informational questions must never execute an app mentioned in the question.
    if re.match(r"^(?:what\b|why\b|how\b|explain\b|describe\b|compare\b|tell me about\b)", norm):
        return ExtractedSlots(action=OperatorAction.GENERAL_COMMAND, raw_prompt=raw, confidence=1.0)

    # 1. REMINDER FOLLOW-UP DELETE (Check later then ask to delete)
    # e.g.: "Open Notepad, write hello, save it as notes.txt on the Desktop, remind me in 10 minutes to check it"
    # or: "Desktop pe report.txt banao, remind me in 5 minutes to check it"
    if (
        (
            "remind me" in norm
            or "yaad dilana" in norm
            or "yaad dila" in norm
            or bool(re.search(r"\bremind\b(?!\.txt|\.md)", norm))
            or "check" in norm
            or "dekh" in norm
        )
        and (
            "minute" in norm
            or "min" in norm
            or "ghante" in norm
            or "hour" in norm
            or "baad" in norm
            or bool(re.search(r"\bin\s+\d+", norm))
        )
        and (
            "save" in norm
            or "banao" in norm
            or "write" in norm
            or "likho" in norm
            or "make" in norm
            or "create" in norm
            or "likh" in norm
        )
    ):
        file_name = _extract_filename(norm)
        content = (
            _extract_content_after_with(raw)
            or _extract_notepad_content(raw)
            or _extract_quoted_or_content(raw)
        )
        folder: str | None = (
            "Documents"
            if "documents" in norm
            else ("Downloads" if "downloads" in norm else "Desktop")
        )
        time_expr = _extract_time_expr(norm) or "10 minutes"

        missing = []
        if not file_name:
            missing.append("file_name")

        clarification = None
        if missing:
            clarification = "What name should I give the file to check later?"

        return ExtractedSlots(
            action=OperatorAction.REMINDER_FOLLOW_UP_DELETE,
            file_name=file_name,
            folder=folder,
            content=content or "Notes",
            time_expr=time_expr,
            app="Notepad" if ("notepad" in norm) else None,
            raw_prompt=raw,
            missing_slots=missing,
            clarification_question=clarification,
            confidence=0.95,
        )

    # 2. NOTEPAD WRITE AND SAVE (Explicit Notepad request)
    # e.g.: "Open Notepad, write Meeting Summary, save it as summary.txt on the Desktop"
    # or: "Notepad kholo, usme likho Kal test hai, aur Desktop pe notes.txt save karo"
    if ("notepad" in norm or "hotepad" in norm or "notpad" in norm) and (
        "save" in norm or "likh" in norm or "write" in norm or "type" in norm
    ):
        file_name = _extract_filename(norm)
        content = _extract_notepad_content(raw) or _extract_quoted_or_content(raw)
        if "save" not in norm and not (file_name and re.search(r"\b(?:banao|create)\b", norm)):
            return ExtractedSlots(action=OperatorAction.NOTEPAD_WRITE, app="Notepad", content=content or "", raw_prompt=raw, confidence=0.95)
        folder = (
            "Desktop" if ("desktop" in norm) else ("Documents" if "documents" in norm else None)
        )

        missing = []
        if not file_name:
            if (
                content
                and len(content.split()) <= 2
                and re.match(r"^[a-zA-Z0-9_\-]+$", content.strip())
            ):
                file_name = f"{content.strip().lower()}.txt"
                clarification = None
            else:
                missing.append("file_name")
                clarification = "What should I name the file in Notepad?"
        else:
            clarification = None

        return ExtractedSlots(
            action=OperatorAction.NOTEPAD_WRITE_SAVE,
            app="Notepad",
            file_name=file_name,
            folder=folder or "Desktop",
            content=content or "",
            raw_prompt=raw,
            missing_slots=missing,
            clarification_question=clarification,
            confidence=0.95,
        )

    # An explicit launch is T1, not a request to compose/send a message.
    launch_text = re.sub(r"^(?:hey|hi|hello)[,\s]+", "", norm).strip(" .!?")
    if re.fullmatch(r"(?:please\s+)?(?:open|launch|start)\s+(?:whatsapp|wa)(?:[,\s]+(?:please|karo))?|(?:whatsapp|wa)\s+(?:kholo|open\s+karo|chalu\s+karo)", launch_text):
        return ExtractedSlots(action=OperatorAction.OPEN_APP, app="WhatsApp", raw_prompt=raw, confidence=0.95)

    # 3. WHATSAPP SEND (English + Hinglish)
    # e.g.: "Open WhatsApp and send I am on my way to Rahul"
    # or: "Whatsapp kholo aur Rahul ko bolo ki main 10 minute mein aa raha hoon"
    # or: "Rahul ko whatsapp karo ki kaam ho gaya"
    # or: "Send WhatsApp message to Priya: ..."
    # or: "Send Rohit a message saying Happy Birthday"
    # or: "Send message to +919876543210: ..."
    if (
        "whatsapp" in norm
        or "wa.me" in norm
        or ("bolo" in norm and "ko" in norm)
        or ("bhejo" in norm and "ko" in norm)
        or norm.startswith("send message to")
        or (norm.startswith("send ") and "message" in norm)
        or (norm.startswith("message to "))
    ):
        contact, message = _extract_whatsapp_slots(raw, norm)
        missing = []
        clarification = None
        if not contact:
            missing.append("contact")
            clarification = "Who would you like to message on WhatsApp?"
        elif not message:
            missing.append("message")
            clarification = f"What message should I send to {contact} on WhatsApp?"

        return ExtractedSlots(
            action=OperatorAction.WHATSAPP_SEND,
            app="WhatsApp",
            contact=contact,
            message=message,
            raw_prompt=raw,
            missing_slots=missing,
            clarification_question=clarification,
            confidence=0.92,
        )

    # 4. CREATE FILE (Direct file creation)
    # e.g.: "Make a file named report.md on the Desktop"
    # or: "Desktop pe tasks.txt naam ki file bana do"
    # or: "Create file hello.txt with content Hello World"
    if (
        "file" in norm
        or "fayil" in norm
        or ".txt" in norm
        or ".md" in norm
        or ".py" in norm
        or ".json" in norm
        or ".csv" in norm
    ) and (
        "create" in norm
        or "make" in norm
        or "banao" in norm
        or "bana do" in norm
        or "likh" in norm
        or "tayyar karo" in norm
    ):
        file_name = _extract_filename(norm)
        content = _extract_content_after_with(raw) or _extract_quoted_or_content(raw) or ""
        folder = (
            "Documents"
            if "documents" in norm
            else (
                "Downloads"
                if "downloads" in norm
                else "Desktop"
            )
        )

        missing = []
        clarification = None
        if not file_name:
            missing.append("file_name")
            clarification = "What name should I give the file?"

        return ExtractedSlots(
            action=OperatorAction.CREATE_FILE,
            file_name=file_name,
            folder=folder,
            content=content,
            raw_prompt=raw,
            missing_slots=missing,
            clarification_question=clarification,
            confidence=0.90,
        )

    # 5. WINDOW CONTROL
    # e.g.: "Minimize Chrome", "Maximize Notepad", "Snap Calculator left", "Window close karo"
    window_match = _extract_window_control(raw, norm)
    if window_match:
        return window_match

    # 6. SCREENSHOT TO FOLDER
    if (
        "screenshot" in norm
        or "screen grab" in norm
        or "capture full screen" in norm
        or "capture screen" in norm
    ):
        folder = (
            "Documents"
            if "documents" in norm
            else ("Downloads" if "downloads" in norm else "Desktop")
        )
        return ExtractedSlots(
            action=OperatorAction.SCREENSHOT_TO_FOLDER,
            folder=folder,
            raw_prompt=raw,
            confidence=0.92,
        )

    # 7. FIND AND OPEN FILE
    if (
        ("find" in norm or "search" in norm or "dhoondh" in norm or "dhoondo" in norm or "khojo" in norm)
        and ("file" in norm or "." in norm or "computer me" in norm or "show it" in norm)
        and not any(
            w in norm for w in ("youtube", "yt", "google", "web", "duckduckgo", "bing", "internet")
        )
    ):
        fn = _extract_filename(norm) or _extract_quoted_or_content(raw)
        missing = []
        clarification = None
        if not fn:
            missing.append("file_name")
            clarification = "Which file name should I search for?"
        return ExtractedSlots(
            action=OperatorAction.FIND_OPEN_FILE,
            file_name=fn,
            raw_prompt=raw,
            missing_slots=missing,
            clarification_question=clarification,
            confidence=0.88,
        )

    # 8. SYSTEM VOLUME & MUTE CONTROL
    # e.g.: "Set volume to 50%", "Mute volume", "Unmute", "Volume 30 karo", "Awaaz kam karo"
    if (
        "volume" in norm
        or "awaaz" in norm
        or norm.startswith("mute")
        or "mute karo" in norm
        or "unmute" in norm
    ) and not ("notepad" in norm or "whatsapp" in norm):
        m_lvl = re.search(r"(\d{1,3})", norm)
        if m_lvl:
            return ExtractedSlots(
                action=OperatorAction.SYSTEM_VOLUME,
                content=f"set {m_lvl.group(1)}",
                raw_prompt=raw,
                confidence=0.95,
            )
        elif "unmute" in norm:
            return ExtractedSlots(
                action=OperatorAction.SYSTEM_VOLUME,
                content="unmute",
                raw_prompt=raw,
                confidence=0.95,
            )
        elif "mute" in norm:
            return ExtractedSlots(
                action=OperatorAction.SYSTEM_VOLUME,
                content="mute",
                raw_prompt=raw,
                confidence=0.95,
            )

    # 9. YOUTUBE IN JARVIS BROWSER (Visible headed Chromium with separate profile)
    # e.g.: "search YouTube for lofi beats and open the first result", "open YouTube and play husn",
    # "youtube pe lofi songs chalao", "youtube kholo aur romantic songs chalao"
    if re.search(r"\b(?:youtube|yt)\b", norm) and any(
        kw in norm for kw in ("play", "search", "chalao", "bajao", "first result")
    ):
        yt_query = None
        # Hinglish patterns
        m_hin_yt = re.search(
            r"(?:youtube\s+(?:pe|par)\s+|youtube\s+kholo\s+aur\s+)(.*?)(?:\s+chalao|\s+bajao|\s+search\s+karo|$)",
            raw,
            re.IGNORECASE,
        )
        if (
            m_hin_yt
            and m_hin_yt.group(1).strip()
            and m_hin_yt.group(1).strip().lower() not in ("youtube", "yt")
        ):
            yt_query = m_hin_yt.group(1).strip()

        # English patterns
        if not yt_query:
            m_eng_yt = re.search(
                r"(?:search\s+youtube\s+for|open\s+youtube\s+and\s+play|play|search\s+for)\s+(.*?)(?:\s+on\s+youtube|\s+and\s+open\s+the\s+first\s+result|$)",
                raw,
                re.IGNORECASE,
            )
            if (
                m_eng_yt
                and m_eng_yt.group(1).strip()
                and m_eng_yt.group(1).strip().lower() not in ("youtube", "yt")
            ):
                yt_query = m_eng_yt.group(1).strip()

        if yt_query:
            return ExtractedSlots(
                action=OperatorAction.JARVIS_BROWSER_YOUTUBE,
                content=yt_query,
                raw_prompt=raw,
                confidence=0.95,
            )

    # 10. WEB SEARCH & ALLOWLISTED BROWSER URL
    # e.g.: "Search Google for python docs", "Search DuckDuckGo for fast inference", "google pe weather search karo"
    if ("search" in norm or "dhoondo" in norm or "search karo" in norm) and any(
        se in norm for se in ("google", "web", "duckduckgo", "bing", "internet")
    ):
        m_q = re.search(
            r"(?:for|pe)\s+(.*?)(?:\s+on\s+(?:google|web|duckduckgo|bing)|\s+search\s+karo|$)",
            raw,
            re.IGNORECASE,
        )
        q = m_q.group(1).strip() if m_q else ""
        browser = "Edge" if "edge" in norm else ("Brave" if "brave" in norm else "Chrome")
        if q:
            return ExtractedSlots(
                action=OperatorAction.WEB_SEARCH,
                content=q,
                app=browser,
                raw_prompt=raw,
                confidence=0.92,
            )

    # Direct URL navigation
    m_url = re.search(r"(https?://[^\s]+|[a-zA-Z0-9_\-]+\.(?:org|com|edu|gov|io|net)[^\s]*)", raw)
    if m_url and any(kw in norm for kw in ("open", "kholo", "navigate", "go to")):
        found_url = m_url.group(1).strip()
        if not found_url.startswith("http"):
            found_url = f"https://{found_url}"
        browser = "Edge" if "edge" in norm else ("Brave" if "brave" in norm else "Chrome")
        return ExtractedSlots(
            action=OperatorAction.OPEN_BROWSER_URL,
            url=found_url,
            app=browser,
            raw_prompt=raw,
            confidence=0.95,
        )

    # 11. OPEN APP & SPOTIFY
    # e.g.: "Open Chrome and open YouTube", "Open YouTube", "Open Spotify and play husn", "Open Calculator"
    if "spotify" in norm or "sptoify" in norm or "spotfy" in norm:
        song_query = None
        m_play = re.search(r"(?:play|chalao|bajao|search)\s+(.*)", raw, re.IGNORECASE)
        if m_play:
            song_query = m_play.group(1).strip()
        return ExtractedSlots(
            action=OperatorAction.OPEN_APP,
            app="Spotify",
            message=song_query,
            raw_prompt=raw,
            confidence=0.95,
        )

    target_url = None
    if re.search(r"\b(?:youtube|yt)\b", norm):
        target_url = "https://www.youtube.com"
    elif "github" in norm:
        target_url = "https://github.com"
    elif "google" in norm and ("open" in norm or "search" in norm):
        target_url = "https://www.google.com"

    if target_url:
        browser_app = (
            "Chrome"
            if ("chrome" in norm or not ("edge" in norm or "brave" in norm))
            else ("Edge" if "edge" in norm else "Brave")
        )
        return ExtractedSlots(
            action=OperatorAction.OPEN_APP,
            app=browser_app,
            url=target_url,
            raw_prompt=raw,
            confidence=0.92,
        )

    if (
        norm.startswith("open ")
        or norm.startswith("launch ")
        or "kholo" in norm
        or "open karo" in norm
        or "chalu karo" in norm
        or "open" in norm
        or "launch" in norm
    ):
        app_name = _extract_app_name(norm)
        if app_name:
            return ExtractedSlots(
                action=OperatorAction.OPEN_APP,
                app=app_name,
                raw_prompt=raw,
                confidence=0.88,
            )

    # Default fallback to GENERAL_COMMAND
    return ExtractedSlots(
        action=OperatorAction.GENERAL_COMMAND,
        raw_prompt=raw,
        confidence=0.5,
    )


def _extract_filename(text: str) -> str | None:
    """Extract filename with extension or explicitly named target."""
    # Match patterns like "named <name>" or "naam ki <name>" or file with extension
    m_ext = re.search(r"([a-zA-Z0-9_\-]+\.(?:txt|md|py|json|csv|docx|pdf|log|pptx|xlsx))", text)
    if m_ext:
        return m_ext.group(1)

    m_named = re.search(r"(?:named|called|as|naam ki|naam se)\s+([a-zA-Z0-9_\-\.]+)", text)
    if m_named:
        name = m_named.group(1).strip()
        if "." not in name:
            name += ".txt"
        return name
    return None


def _extract_quoted_or_content(text: str) -> str | None:
    """Extract content inside quotes."""
    m = re.search(r"[\"']([^\"']+)[\"']", text)
    return m.group(1).strip() if m else None


def _extract_notepad_content(raw: str) -> str | None:
    """Extract content text strictly bounded before save/filename/location clauses.

    Supports English, Hinglish, and Roman Hindi patterns, handles internal commas,
    and respects explicit single/double quotes.
    """
    # 1. Prefer explicit quotes (single or double) if not just a filename
    m_quote = re.search(r"[\"']([^\"']+)[\"']", raw)
    if m_quote:
        val = m_quote.group(1).strip()
        if not re.match(r"^[a-zA-Z0-9_\-]+\.[a-zA-Z0-9]+$", val):
            return val

    # 2. Hindi syntax: "notepad mein <content> likho"
    m_hin_pre = re.search(
        r"(?:notepad\s+(?:mein|me|pe)\s+)(.*?)\s+(?:likho|likh\s*do|type\s*(?:karo|kar\s*do)?)\b",
        raw,
        re.IGNORECASE,
    )
    if m_hin_pre:
        candidate = m_hin_pre.group(1).strip()
        if candidate and candidate.lower() not in ("usme", "isme", "ek", "kuch", "file"):
            return candidate

    # 3. Post-write keywords: write / likho / likh do / type / likhiye
    m_write = re.search(
        r"(?:write|likho|likh\s*do|type|usme\s+likho|me\s+likho|mein\s+likho|likhiye|usme\s+likhiye)\s+(.+)",
        raw,
        re.IGNORECASE,
    )
    if not m_write:
        return None

    tail = m_write.group(1).strip()

    # Termination delimiters (case-insensitive)
    delimiters = [
        r"(?:,\s*|\s+)(?:and\s+)?save\s+(?:it\s+)?(?:as|to|on|in)\b",
        r"(?:,\s*|\s+)(?:and\s+)?save\s+it\b",
        r"(?:,\s*|\s+)(?:and\s+)?save\s+on\b",
        r"(?:,\s*|\s+)(?:and\s+)?save\s+in\b",
        r"(?:,\s*|\s+)(?:and\s+)?save\s+to\b",
        r"(?:,\s*|\s+)(?:and\s+)?save\s+as\b",
        r"(?:,\s*|\s+)named\b",
        r"(?:,\s*|\s+)with\s+name\b",
        r"(?:,\s*|\s+)in\s+notepad\b",
        r"(?:,\s*|\s+)aur\s+[a-zA-Z0-9_\-\.]+\s+naam\s+se\b",
        r"(?:,\s*|\s+)[a-zA-Z0-9_\-\.]+\s+naam\s+se\b",
        r"(?:,\s*|\s+)aur\s+documents\s+me\s+save\b",
        r"(?:,\s*|\s+)aur\s+documents\s+me\b",
        r"(?:,\s*|\s+)documents\s+me\s+save\b",
        r"(?:,\s*|\s+)aur\s+desktop\s+me\b",
        r"(?:,\s*|\s+)aur\s+(?:file\s+)?save\b",
        r"(?:,\s*|\s+)save\s+(?:karo|kar\s*do)\b",
        r"(?:,\s*|\s+)desktop\s+pe\s+[a-zA-Z0-9_\-\.]+\s+(?:save|banao)\b",
        r"(?:,\s*|\s+)Desktop\s+pe\s+[a-zA-Z0-9_\-\.]+\b",
        r"(?:,\s*|\s+)desktop\s+pe\s+save\b",
        r"(?:,\s*|\s+)aur\s+desktop\s+pe\b",
    ]

    earliest_idx = len(tail)
    for delim in delimiters:
        m = re.search(delim, tail, re.IGNORECASE)
        if m and m.start() < earliest_idx:
            earliest_idx = m.start()

    content = tail[:earliest_idx].strip().strip("\"'").strip(",")
    return content if content else None


def _extract_content_after_write(text: str) -> str | None:
    """Backward-compatible alias for _extract_notepad_content."""
    return _extract_notepad_content(text)


def _extract_content_after_with(text: str) -> str | None:
    """Extract payload after 'with content' or 'jisme likho'."""
    m = re.search(r"(?:with content|content|jisme likho|jisme ho|jisme)\s+(.*?)$", text, re.IGNORECASE)
    if not m:
        return None
    val = m.group(1).strip()
    delims = [
        r",\s*(?:check|remind|dekh|\d+\s*(?:minute|min|hour|ghante))",
        r"\s+(?:remind\s+me|check\s+it|\d+\s*(?:minute|min)\s+baad)",
    ]
    for d in delims:
        m_cut = re.search(d, val, re.IGNORECASE)
        if m_cut:
            val = val[: m_cut.start()]
            break
    val = re.sub(
        r"\s+(?:likhe hon|likha ho|likha hai|likha hua hai|likhe hue hon)$",
        "",
        val,
        flags=re.IGNORECASE,
    )
    return val.strip().strip("\"'")


def _extract_time_expr(text: str) -> str | None:
    """Extract reminder time duration like 'in 10 minutes', '5 min baad'."""
    m_hin = re.search(
        r"(\d+\s*(?:minutes?|mins?|ghante|hours?|hrs?|seconds?|secs?))\s*(?:baad|mein|me)", text
    )
    if m_hin:
        val = m_hin.group(1).strip()
        parts = val.split()
        if len(parts) == 2 and parts[1] == "minute" and parts[0] != "1":
            return f"{parts[0]} minutes"
        return val
    m = re.search(r"(?:in\s+)?(\d+\s*(?:minutes?|mins?|hours?|hrs?|seconds?|secs?))", text)
    if m:
        val = m.group(1).strip()
        parts = val.split()
        if len(parts) == 2 and parts[1] == "minute" and parts[0] != "1":
            return f"{parts[0]} minutes"
        return val
    return None


_WHATSAPP_LAUNCH_PREFIX_RE = re.compile(
    r"^(?:(?:hey|hi|hello|please|pls|just)\s+)*"
    r"(?:(?:open|launch|start)\s+(?:the\s+)?(?:whatsapp|wa)"
    r"|(?:whatsapp|wa)\s+(?:kholo|khol\s+do|open\s+karo|chalu\s+karo))"
    r"(?:\s*(?:,|and|aur|then|phir|&)\s*|\s+)+",
    re.IGNORECASE,
)

# Separates a (possibly multi-word) recipient name from the message body.
# Allows hyphenated names/phones like Jean-Luc or +1-202-555-0192 while treating
# spaced or trailing-word hyphens ('papa badmosh- kya', 'papa badmosh - kya') as delimiters.
_WHATSAPP_MSG_DELIM = r"(?:\s*:\s*|\s+-\s*|-\s+|\s+(?:saying|that|ki)\s+)"

_NON_CONTACT_TOKENS = frozenset(
    {
        "a",
        "an",
        "and",
        "aur",
        "bhejo",
        "bolo",
        "in",
        "just",
        "kaho",
        "karo",
        "kholo",
        "launch",
        "likho",
        "me",
        "mein",
        "message",
        "msg",
        "on",
        "open",
        "par",
        "pe",
        "phir",
        "please",
        "pls",
        "se",
        "send",
        "start",
        "text",
        "the",
        "then",
        "to",
        "wa",
        "whatsapp",
    }
)


def _clean_whatsapp_contact(candidate: str | None) -> str | None:
    """Normalize a candidate WhatsApp contact and reject grammatical connector words."""
    if not candidate:
        return None
    cleaned = re.sub(r"\s+ko$", "", candidate.strip(), flags=re.IGNORECASE).strip("\"' ,.-")
    if not cleaned:
        return None
    words = [w.lower() for w in cleaned.split()]
    if cleaned.lower() in _NON_CONTACT_TOKENS or all(w in _NON_CONTACT_TOKENS for w in words):
        return None
    return cleaned


def _extract_whatsapp_slots(raw: str, norm: str) -> tuple[str | None, str | None]:
    """Parse WhatsApp contact and message from English or Hinglish phrasing."""
    contact: str | None = None
    message: str | None = None

    # Strip leading "open whatsapp and ..." / "whatsapp kholo aur ..." when followed by command clauses.
    body = raw.strip()
    stripped = _WHATSAPP_LAUNCH_PREFIX_RE.sub("", body, count=1).strip()
    if stripped:
        body = stripped

    # 1. Explicit recipient with delimiter: "send [whatsapp] [a] message/text to <contact> (:|-|saying|that|ki) <msg>"
    m_col = re.search(
        rf"(?:write|send|type)\s+(?:(?:whatsapp|wa)\s+)?(?:a\s+)?(?:message|msg|text)\s+to\s+([a-zA-Z0-9_\-\+\s]+?){_WHATSAPP_MSG_DELIM}(.+)$",
        body,
        re.IGNORECASE,
    )
    if m_col:
        c = _clean_whatsapp_contact(m_col.group(1))
        m = m_col.group(2).strip()
        if c and m:
            return c, m

    # 2. "send <contact> [a] [whatsapp] message/text [saying|that|:|-] <msg>"
    m_eng2 = re.search(
        r"send\s+([a-zA-Z0-9_\-\+\s]+?)\s+(?:a\s+)?(?:(?:whatsapp|wa)\s+)?(?:message|msg|text)(?:\s*:\s*|\s+-\s*|-\s+|\s+(?:saying|that|ki)\s+|\s+)(.+)$",
        body,
        re.IGNORECASE,
    )
    if m_eng2:
        c = _clean_whatsapp_contact(m_eng2.group(1))
        m = m_eng2.group(2).strip()
        if c and m:
            return c, m

    # 3. Direct verb with delimiter: "[whatsapp] (text|message|msg) [to] <contact> (:|-|saying|that|ki) <msg>"
    m_delim = re.search(
        rf"^(?:(?:write|send|type)\s+(?:a\s+)?)?(?:(?:whatsapp|wa)\s+)?(?:message|msg|text)(?:\s+to)?\s+([a-zA-Z0-9_\-\+\s]+?){_WHATSAPP_MSG_DELIM}(.+)$",
        body,
        re.IGNORECASE,
    )
    if m_delim:
        c = _clean_whatsapp_contact(m_delim.group(1))
        m = m_delim.group(2).strip()
        if c and m:
            return c, m

    # 4. Hinglish Pattern 0: "whatsapp pe/par <contact> ko [message|text] <verb> [ki] <msg>"
    if not contact:
        m_wa_ko = re.search(
            r"(?:whatsapp|wa)\s+(?:pe|par|me|mein)\s+([a-zA-Z0-9_\-\+\s]+?)\s+ko\s+(?:(?:sandesh|message|msg|text)\s+)?(?:likho|bolo|kaho|bhejo|karo)(?:\s+ki)?\s+(.*)",
            body,
            re.IGNORECASE,
        )
        if m_wa_ko:
            c = _clean_whatsapp_contact(m_wa_ko.group(1))
            if c:
                contact = c
                message = m_wa_ko.group(2).strip()

    # 5. Hinglish Pattern 1: "[whatsapp] <contact> ko [whatsapp [par|pe]] [sandesh|message|msg|text] (bhejo|karo|likho|bolo|kaho) [ki] <msg>"
    if not contact:
        m_hin0 = re.search(
            r"^(?:(?:whatsapp|wa)\s+)?([a-zA-Z0-9_\-\+\s]+?)\s+ko\s+(?:(?:whatsapp|wa)\s+(?:(?:pe|par|me|mein)\s+)?)?(?:(?:sandesh|message|msg|text)\s+)?(?:bhejo|karo|likho|bolo|kaho)(?:\s+ki)?\s+(.*)",
            body,
            re.IGNORECASE,
        )
        if m_hin0:
            c = _clean_whatsapp_contact(m_hin0.group(1))
            if c:
                contact = c
                message = m_hin0.group(2).strip()

    # 6. WhatsApp <contact> text <msg> (skip connector words like "and"/"aur"/"pe")
    if not contact:
        m_wa_txt = re.search(
            r"(?:whatsapp|wa)\s+([a-zA-Z0-9_\-\+]+)\s+text\s+(.*)",
            raw,
            re.IGNORECASE,
        )
        if m_wa_txt:
            c = _clean_whatsapp_contact(m_wa_txt.group(1))
            if c:
                contact = c
                message = m_wa_txt.group(2).strip()

    # 7. English Pattern 1: "send <message> to <person>"
    if not contact:
        m_eng1 = re.search(
            r"send\s+(.*?)\s+to\s+([a-zA-Z0-9_\-\+\s]+?)(?:\s+on\s+whatsapp)?$",
            body,
            re.IGNORECASE,
        )
        if m_eng1:
            msg_part = m_eng1.group(1).strip()
            c = _clean_whatsapp_contact(m_eng1.group(2))
            if c:
                contact = c
                if msg_part.lower().startswith("whatsapp message"):
                    msg_part = msg_part[16:].strip()
                if msg_part.lower() in ("whatsapp message", "a message", "message", "whatsapp", "msg", "text", "a text"):
                    msg_part = ""
                message = msg_part

    # 8. Delimiter-less fallback: "(text|message|msg) [to] <single_token_contact> [<msg>]"
    if not contact:
        m_eng3 = re.search(
            r"^(?:message|msg|text)(?:\s+to)?\s+([a-zA-Z0-9_\-\+]+)(?:\s+(.*))?$",
            body,
            re.IGNORECASE,
        )
        if m_eng3:
            c = _clean_whatsapp_contact(m_eng3.group(1))
            if c:
                contact = c
                message = (m_eng3.group(2) or "").strip()

    # Clean trailing compound clauses and quotes on message
    if message:
        message = re.sub(
            r"\s+and\s+(?:also\s+)?in\s+(?:notepad|hotepad|calc|chrome).*$",
            "",
            message,
            flags=re.IGNORECASE,
        ).strip()
        message = message.strip("\"' ")
        if not message:
            message = None
    return contact, message


def _extract_window_control(raw: str, norm: str) -> ExtractedSlots | None:
    """Match window actions like minimize, maximize, snap, close."""
    act: str | None = None
    if "snap" in norm and "left" in norm:
        act = "snap_left"
    elif "snap" in norm and "right" in norm:
        act = "snap_right"
    else:
        actions = {
            "minimize": "minimize",
            "maximize": "maximize",
            "focus": "focus",
            "close": "close",
            "chhota karo": "minimize",
            "bada karo": "maximize",
            "band karo": "close",
        }
        for kw, a in actions.items():
            if kw in norm:
                act = a
                break

    if act:
        app = _extract_app_name(norm)
        return ExtractedSlots(
            action=OperatorAction.WINDOW_CONTROL,
            window_action=act,  # type: ignore[arg-type]
            app=app,
            raw_prompt=raw,
            confidence=0.90,
        )
    return None


def _extract_app_name(norm: str) -> str | None:
    """Extract well-known app names or target apps."""
    if "vs code" in norm or "vscode" in norm or "code" in norm:
        return "VS Code"
    if "calculator" in norm or "calc" in norm:
        return "Calculator"
    if "paint" in norm or "mspaint" in norm:
        return "Paint"
    if "explorer" in norm or "file explorer" in norm or "files" in norm:
        return "Explorer"
    if "notepad" in norm or "notpad" in norm:
        return "Notepad"
    if "spotify" in norm or "sptoify" in norm or "spotfy" in norm:
        return "Spotify"
    if "vlc" in norm:
        return "Vlc"
    if "chrome" in norm:
        return "Chrome"
    if "edge" in norm:
        return "Edge"
    if "brave" in norm:
        return "Brave"
    if "whatsapp" in norm or re.search(r"\bwa\b", norm):
        return "WhatsApp"
    if "cmd" in norm or "terminal" in norm or "powershell" in norm:
        return "Terminal"
    generic = re.match(r"^(?:hey[,\s]+)?(?:please\s+)?(?:open|launch|start)\s+(?:the\s+)?(.+?)[.!]?$", norm)
    return generic.group(1).strip() if generic else None


async def extract_slots_hybrid(text: str, model: str | None = None) -> ExtractedSlots:
    """Hybrid intent and slot extraction: deterministic rules first, with local LLM fallback."""
    # 1. Deterministic rules
    rule_res = extract_slots(text)

    # Recipient and outgoing content must come from the user's words, including
    # the decision that a field is missing. A model cannot fill those blanks.
    if rule_res.action == OperatorAction.WHATSAPP_SEND:
        return rule_res

    # If high confidence and no missing slots, return rule result immediately
    if (
        rule_res.action != OperatorAction.GENERAL_COMMAND
        and not rule_res.missing_slots
        and rule_res.confidence >= 0.85
    ):
        return rule_res

    # 2. Local LLM fallback
    from backend.brain.ollama import ollama_provider
    from backend.brain.router import ModelRole, model_router

    model = model or model_router.get_model_for_role(ModelRole.TOOL_CALLING)
    if model_router.is_model_blocked_for_agent_roles(model)[0]:
        logger.warning("Policy-blocked model cannot interpret desktop actions")
        return rule_res

    if not await ollama_provider.is_reachable():
        logger.debug("Ollama offline; returning deterministic rule result.")
        return rule_res

    system_prompt = (
        "You are an intent and slot extraction engine for a Windows PC desktop operator.\n"
        "Analyze the user command (in English, Hinglish, or Roman Hindi) and extract slots as strict JSON.\n"
        "Allowed actions: whatsapp_send, create_file, notepad_write_save, open_app, window_control, "
        "reminder_follow_up_delete, find_and_open_file, screenshot_to_folder, general_command.\n"
        "Allowed window_actions: focus, minimize, maximize, snap_left, snap_right, close.\n"
        "Output JSON schema:\n"
        "{\n"
        '  "action": "...",\n'
        '  "app": "... or null",\n'
        '  "contact": "... or null",\n'
        '  "message": "... or null",\n'
        '  "file_name": "... or null",\n'
        '  "folder": "... or null",\n'
        '  "content": "... or null",\n'
        '  "time_expr": "... or null",\n'
        '  "window_action": "... or null"\n'
        "}\n"
        "Output ONLY valid JSON."
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": text},
    ]

    for attempt in range(3):  # initial + max 2 retries
        try:
            resp = await ollama_provider.chat(
                messages=messages,
                model=model,
                temperature=0.1,
                num_ctx=2048,
                max_tokens=150,
                format="json",
            )
            raw_content = resp.content.strip()
            # Clean possible markdown fence
            if raw_content.startswith("```"):
                import re

                raw_content = re.sub(r"^```(?:json)?\s*", "", raw_content)
                raw_content = re.sub(r"\s*```$", "", raw_content)

            import json

            data = json.loads(raw_content)

            act_str = str(data.get("action", "")).lower().strip()
            try:
                action = OperatorAction(act_str)
            except ValueError:
                action = OperatorAction.GENERAL_COMMAND

            missing: list[str] = []
            clarification: str | None = None

            if action == OperatorAction.WHATSAPP_SEND:
                # No deterministic send intent was recognized above. Never let
                # model output invent an external message from another request.
                return rule_res

            elif action in (
                OperatorAction.CREATE_FILE,
                OperatorAction.NOTEPAD_WRITE_SAVE,
                OperatorAction.REMINDER_FOLLOW_UP_DELETE,
            ):
                if not data.get("file_name"):
                    missing.append("file_name")
                    clarification = "What name should I give the file?"

            elif action == OperatorAction.FIND_OPEN_FILE and not data.get("file_name"):
                missing.append("file_name")
                clarification = "Which file name should I search for?"

            return ExtractedSlots(
                action=action,
                app=data.get("app"),
                contact=data.get("contact"),
                message=data.get("message"),
                file_name=data.get("file_name"),
                folder=data.get("folder")
                or (
                    "Desktop"
                    if action
                    in (
                        OperatorAction.CREATE_FILE,
                        OperatorAction.NOTEPAD_WRITE_SAVE,
                        OperatorAction.REMINDER_FOLLOW_UP_DELETE,
                    )
                    else None
                ),
                content=data.get("content") or "",
                time_expr=data.get("time_expr"),
                window_action=data.get("window_action"),
                raw_prompt=text,
                missing_slots=missing,
                clarification_question=clarification,
                confidence=0.92,
            )
        except Exception as e:
            logger.debug("LLM extraction attempt %d failed: %s", attempt + 1, e)
            messages.append(
                {"role": "assistant", "content": raw_content if "raw_content" in locals() else ""}
            )
            messages.append(
                {
                    "role": "user",
                    "content": "Previous output was invalid JSON. Output ONLY valid JSON matching schema.",
                }
            )

    return rule_res
