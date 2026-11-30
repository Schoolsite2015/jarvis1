"""Local form intent and URL follow-up; no model, browser action or private values."""

import contextlib
import hashlib
import re
from typing import Any

from backend.forms.live_schema import target_url
from backend.vault.crypto import VaultError


def form_command(text: str, turn_id: str, awaiting_url: bool = False) -> tuple[str, dict[str, Any]] | None:
    plain = re.sub(r"^(?:(?:hey|please)\s+)?jarvis[,\s:]+", "", text.strip(), flags=re.I).strip(" .!?")
    if plain.casefold() in {"stop", "stop everything", "emergency stop", "kill switch", "cancel all"}:
        return None
    cancel = bool(re.fullmatch(r"(?:cancel|stop|close|dismiss) (?:the |my |this )?(?:(?:application|registration|admission|scholarship) )?form(?: filling| task| workflow)?", plain, re.I))
    intent = bool(re.search(r"\b(?:fill(?:\s+out)?|complete|apply(?:\s+to|\s+on)?)\b.{0,180}\b(?:form|application|registration|admission|scholarship|portal)\b", plain, re.I))
    if not (cancel or intent or awaiting_url):
        return None
    url = ""
    match = re.search(r"https://[^\s<>\"']+", plain)
    if awaiting_url and not intent and not cancel and not match and re.match(r"(?:open|launch|call|send|show|what|set|remind|play|pause|turn)\b", plain, re.I):
        return None
    if match and not cancel:
        with contextlib.suppress(ValueError, VaultError):
            url, _ = target_url(match[0].rstrip(".,"))
    state = "close" if cancel else "ready" if url else "awaiting_url"
    reply = (
        "Form filling cancelled. Its owned browser and private task will close; saved documents remain encrypted."
        if cancel
        else "I’m starting your application task beside this conversation. Approve secure access and opening this website, then I’ll inspect its real fields and ask only for relevant documents or missing details. Keep private values in the secure task, not chat. I’ll stop for your final review before submission."
        if url
        else "Which website should I use? Paste its public HTTPS form address here. I’ll open the secure form task beside this conversation. Supply private details and documents in that task, not chat."
    )
    return reply, {
        "tool_name": "live_form_workflow",
        "success": True,
        "private_form_input": True,
        "output": {
            "navigate_to": "live_form",
            "url": url,
            "state": state,
            "request_id": hashlib.sha256(turn_id.encode()).hexdigest(),
        },
    }
