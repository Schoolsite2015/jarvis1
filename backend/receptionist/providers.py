"""Realtime voice provider abstraction for Call Center sessions."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


@dataclass(slots=True)
class RealtimeConnected:
    provider: str
    model: str
    sample_rate: int = 24000


@dataclass(slots=True)
class RealtimeAudioDelta:
    pcm: bytes
    sample_rate: int = 24000


@dataclass(slots=True)
class RealtimeTranscriptDelta:
    role: Literal["user", "assistant"]
    text: str
    final: bool = True
    language: str | None = None
    source: str = "realtime"


@dataclass(slots=True)
class RealtimeInterrupted:
    reason: str = "caller_barge_in"


@dataclass(slots=True)
class RealtimeTurnComplete:
    interaction_status: str | None = None


@dataclass(slots=True)
class RealtimeToolCall:
    calls: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class RealtimeStateChange:
    state: str


@dataclass(slots=True)
class RealtimeError:
    code: str
    message: str
    recoverable: bool = True


RealtimeEvent = (
    RealtimeConnected
    | RealtimeAudioDelta
    | RealtimeTranscriptDelta
    | RealtimeInterrupted
    | RealtimeTurnComplete
    | RealtimeToolCall
    | RealtimeStateChange
    | RealtimeError
)


@dataclass(slots=True)
class RealtimeSessionConfig:
    model: str
    language: str
    system_instruction: str
    tools: list[dict[str, Any]]
    voice_name: str = "Kore"
    api_version: str = "v1beta"
    connect_timeout_sec: float = 6.0
    opening_prompt: str = ""


class RealtimeVoiceSession(Protocol):
    provider_id: str
    model: str
    is_cloud: bool
    output_sample_rate: int

    async def start(self) -> None: ...

    async def send_audio(self, pcm_16k: bytes) -> None: ...

    async def send_audio_end(self) -> None: ...

    async def send_text(self, text: str, *, end_of_turn: bool = True) -> None: ...

    async def send_tool_results(self, responses: list[dict[str, Any]]) -> None: ...

    def events(self) -> AsyncIterator[RealtimeEvent]: ...

    async def close(self) -> None: ...


class RealtimeVoiceProvider(Protocol):
    provider_id: str
    is_cloud: bool
    label: str

    def create_session(self, config: RealtimeSessionConfig) -> RealtimeVoiceSession: ...
