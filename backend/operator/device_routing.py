"""Device selection shared by text/voice operator entry points; no app-specific commands."""

import re
import time
from dataclasses import dataclass
from typing import Literal

Device = Literal["pc", "android"]

_MARKERS: tuple[tuple[Device, re.Pattern[str]], ...] = (
    ("android", re.compile(r"\b(?:on|in)\s+(?:my\s+|the\s+)?(?:phone|mobile|android)\b|\b(?:phone|mobile|android)\s+(?:pe|par|mein)\b|(?:मेरे\s+)?(?:फोन|फ़ोन|मोबाइल|एंड्रॉइड)\s+(?:पर|पे|में)", re.I)),
    ("pc", re.compile(r"\b(?:on|in)\s+(?:my\s+|the\s+)?(?:pc|computer|desktop|laptop)\b|\b(?:pc|computer|desktop|laptop)\s+(?:pe|par|mein)\b|(?:मेरे\s+)?(?:पीसी|कंप्यूटर)\s+(?:पर|पे|में)", re.I)),
)
_WAKE = re.compile(r"^(?:(?:hey|okay|ok|please|hello|ab)\s+)?(?:jarvis|जार्विस)(?=[,\s:]|$)[,\s:]*", re.I)


@dataclass(frozen=True)
class DevicePlan:
    device: Device | None
    prompt: str
    explicit: bool = False
    action: str = "legacy_pc"
    question: str | None = None

    @property
    def unavailable_reason(self) -> str | None:
        if self.device == "pc" and self.action in {"navigate_back", "navigate_home", "scroll"}:
            return "PC screen navigation from conversation is not implemented yet. No UI action was executed."
        return None


def is_stop_command(text: str) -> bool:
    normalized = _WAKE.sub("", text.strip()).strip(" .,!?:").casefold()
    return normalized in {"stop", "stop everything", "stop all", "cancel everything", "sab rok do", "ruk jao", "रुको", "सब रोक दो"}


class DeviceRouter:
    def __init__(self) -> None:
        self.contexts: dict[str, tuple[Device, float]] = {}

    def plan(self, text: str, context: str = "desktop") -> DevicePlan:
        raw = _WAKE.sub("", text.strip())
        if is_stop_command(text):
            return DevicePlan(None, raw, action="stop")
        # Quoted message/document contents have no authority to select a device.
        masked = re.sub(r'"[^"\n]*"|“[^”\n]*”|\x27[^\x27\n]*\x27', lambda m: " " * len(m[0]), raw)
        matches = [(device, match) for device, pattern in _MARKERS for match in pattern.finditer(masked)]
        targets = {device for device, _ in matches}
        if len(targets) > 1:
            return DevicePlan(None, raw, action="clarify", question="Which device should handle the next action: PC or phone?")
        if matches and re.match(r"^(?:please\s+)?(?:type|write|send|message|say)\b", raw, re.I):
            return DevicePlan(None, raw, action="clarify", question="Is the device phrase part of the text, or the device to control? Quote the text to keep it exact.")
        cleaned = raw
        for _, match in sorted(matches, key=lambda pair: pair[1].start(), reverse=True):
            cleaned = cleaned[:match.start()] + cleaned[match.end():]
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.!?:") if matches else raw
        action = "legacy_pc"
        if re.fullmatch(r"(?:go |navigate )?back|wapas(?: jao)?|पीछे(?: जाओ)?", cleaned, re.I):
            action = "navigate_back"
        elif re.fullmatch(r"(?:go |navigate )?home|home screen|होम(?: जाओ)?", cleaned, re.I):
            action = "navigate_home"
        elif re.fullmatch(r"scroll(?: a little)?(?: down| up)?|(?:नीचे|ऊपर) स्क्रॉल(?: करो)?", cleaned, re.I):
            action = "scroll"
        elif re.fullmatch(r"(?:list|show|discover|find)(?: installed)? apps", cleaned, re.I):
            action = "list_apps"
        elif re.match(r"^(?:please\s+)?(?:open|launch|start)\s+", cleaned, re.I) or re.search(r"\s+(?:kholo|khol do|खोलो|खोल दो)$", cleaned, re.I):
            action = "launch_app"
        command_like = action != "legacy_pc" or bool(re.match(r"(?:click|tap|search|find|select|type|write|send|create|move|copy|take|show)\b", cleaned, re.I))
        previous = self.contexts.get(context)
        remembered = previous[0] if previous and previous[1] > time.monotonic() else "pc"
        device: Device = next(iter(targets)) if targets else remembered if command_like else "pc"
        if matches:
            self.contexts[context] = (device, time.monotonic() + 300)
            if len(self.contexts) > 128:
                oldest = min(self.contexts, key=lambda key: self.contexts[key][1])
                self.contexts.pop(oldest, None)
        return DevicePlan(device, cleaned, bool(matches), action)


device_router = DeviceRouter()
