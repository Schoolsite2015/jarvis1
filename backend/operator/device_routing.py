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
_POLITE = r"(?:(?:please|just|ab)\s+|(?:can|could|would|will)\s+you\s+)*"
_SYSTEM_REQUEST = re.compile(
    r"^" + _POLITE + r"(?:(?:turn|switch)\b(?=.*\b(?:off|of|on)\b)|power\s*(?:off|on|down|up)\b|"
    r"shut\s*down\b|(?:restart|reboot|lock|unlock|wake|mute|unmute|reset)\b)|"
    r"\b(?:band|chalu|restart|reboot|lock|unlock)\s+(?:karo|kar do|kardo)\s*[.!?]*$|"
    r"(?:बंद|चालू|रीस्टार्ट|रिस्टार्ट|रीबूट|लॉक|अनलॉक)\s+(?:करो|कर दो)\s*[.!?]*$",
    re.I,
)
_PHONE_OBJECT = re.compile(
    r"\b(?:(?:my|the|this|mera|mere)\s+)?(?:phone|mobile|android(?!\s+studio\b))\b|"
    r"(?:(?:मेरा|मेरे)\s+)?(?:फोन|फ़ोन|मोबाइल|एंड्रॉइड)", re.I,
)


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
        system_request = bool(_SYSTEM_REQUEST.search(masked))
        # A device may be the direct object, not just an "on my phone" suffix.
        # Restrict this to system imperatives so app names/questions/quoted text
        # do not silently select another device.
        if system_request and not any(device == "android" for device, _ in matches):
            matches.extend(("android", match) for match in _PHONE_OBJECT.finditer(masked))
        targets = {device for device, _ in matches}
        if len(targets) > 1:
            return DevicePlan(None, raw, action="clarify", question="Which device should handle the next action: PC or phone?")
        if matches and re.match(r"^(?:please\s+)?(?:type|write|send|message|say)\b", raw, re.I):
            return DevicePlan(None, raw, action="clarify", question="Is the device phrase part of the text, or the device to control? Quote the text to keep it exact.")
        cleaned = raw
        for _, match in sorted(matches, key=lambda pair: pair[1].start(), reverse=True):
            cleaned = cleaned[:match.start()] + cleaned[match.end():]
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.!?:") if matches else raw
        intent = re.sub(r"^" + _POLITE, "", cleaned, count=1, flags=re.I).strip(" ,.!?:")
        action = "legacy_pc"
        if system_request:
            action = "phone_system_control"
        elif re.fullmatch(r"(?:go |navigate )?back|wapas(?: jao)?|पीछे(?: जाओ)?", intent, re.I):
            action = "navigate_back"
        elif re.fullmatch(r"(?:(?:go|navigate)(?: to)? )?(?:the )?home(?: screen)?|होम(?: जाओ)?", intent, re.I):
            action = "navigate_home"
        elif re.fullmatch(r"scroll(?: a little)?(?: down| up)?|(?:नीचे|ऊपर) स्क्रॉल(?: करो)?", intent, re.I):
            action = "scroll"
        elif re.fullmatch(r"(?:list|show|discover|find)(?: installed)? apps", intent, re.I):
            action = "list_apps"
        elif (
            re.match(r"^(?:open|launch|start)\s+", intent, re.I)
            or re.search(r"\s+(?:kholo|khol do|खोलो|खोल दो)$", intent, re.I)
        ) and not re.search(
            r"\b(?:and|aur|then|phir|text|message|msg|write|type|send|save|remind)\b|[,:]",
            intent,
            re.I,
        ):
            action = "launch_app"
        if action != "legacy_pc":
            cleaned = intent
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
