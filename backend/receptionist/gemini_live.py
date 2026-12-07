"""Gemini Live API (BidiGenerateContent WebSocket) realtime voice provider."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import re
from collections.abc import AsyncIterator, Callable
from typing import Any

import websockets

from backend.receptionist.providers import (
    RealtimeAudioDelta,
    RealtimeConnected,
    RealtimeError,
    RealtimeEvent,
    RealtimeInterrupted,
    RealtimeSessionConfig,
    RealtimeToolCall,
    RealtimeTranscriptDelta,
    RealtimeTurnComplete,
)
from backend.receptionist.secrets import reception_secrets_lookup, scrub_secret

_RATE_RE = re.compile(r"rate=(\d+)")


def _parse_pcm_rate(mime_type: str | None, default: int = 24000) -> int:
    if mime_type:
        match = _RATE_RE.search(mime_type)
        if match:
            rate = int(match[1])
            if 8000 <= rate <= 48000:
                return rate
    return default


def _normalize_model_resource(model: str) -> str:
    clean = model.strip()
    return clean if clean.startswith("models/") else f"models/{clean}"


def build_gemini_setup_payload(config: RealtimeSessionConfig) -> dict[str, Any]:
    """Build BidiGenerateContentSetup JSON compatible with preview and 3.8 Live models."""
    model_resource = _normalize_model_resource(config.model)
    lower_model = config.model.lower()
    is_extended_thinking = "extended-thinking" in lower_model

    generation_config: dict[str, Any] = {
        "responseModalities": ["AUDIO"],
    }
    if config.voice_name and config.voice_name.lower() != "default":
        generation_config["speechConfig"] = {
            "voiceConfig": {
                "prebuiltVoiceConfig": {
                    "voiceName": config.voice_name,
                }
            }
        }
    if is_extended_thinking:
        generation_config["thinkingConfig"] = {"thinkingLevel": "low"}

    declarations: list[dict[str, Any]] = []
    for tool in config.tools:
        decl = dict(tool)
        if is_extended_thinking:
            decl["behavior"] = "NON_BLOCKING"
        declarations.append(decl)

    setup: dict[str, Any] = {
        "model": model_resource,
        "generationConfig": generation_config,
        "systemInstruction": {"parts": [{"text": config.system_instruction}]},
        "inputAudioTranscription": {},
        "outputAudioTranscription": {},
        "realtimeInputConfig": {
            "automaticActivityDetection": {
                "disabled": False,
                "prefixPaddingMs": 100,
                "silenceDurationMs": 500,
            }
        },
        "contextWindowCompression": {"slidingWindow": {}},
    }
    if declarations:
        setup["tools"] = [{"functionDeclarations": declarations}]
    return {"setup": setup}


class GeminiLiveSession:
    """Bidirectional 16 kHz PCM in / 24 kHz PCM out session over Gemini Live WebSockets."""

    provider_id = "gemini_live"
    is_cloud = True
    output_sample_rate = 24000

    def __init__(
        self,
        config: RealtimeSessionConfig,
        *,
        api_key: str,
        ws_connect: Any = None,
    ) -> None:
        self.config = config
        self.model = config.model
        self._api_key = api_key
        self._ws_connect = ws_connect or websockets.connect
        self._ws: Any = None
        self._queue: asyncio.Queue[RealtimeEvent | None] = asyncio.Queue()
        self._recv_task: asyncio.Task[None] | None = None
        self._send_lock = asyncio.Lock()
        self._closed = False
        self._started = False

    def _endpoint(self) -> str:
        version = self.config.api_version.strip() or "v1beta"
        return (
            f"wss://generativelanguage.googleapis.com/ws/"
            f"google.ai.generativelanguage.{version}.GenerativeService.BidiGenerateContent"
        )

    async def start(self) -> None:
        if self._started:
            return
        self._started = True
        if not self._api_key:
            raise RuntimeError("Gemini Live API key is not configured in Settings.")

        url = self._endpoint()
        headers = {"x-goog-api-key": self._api_key}
        try:
            self._ws = await asyncio.wait_for(
                self._ws_connect(
                    url,
                    additional_headers=headers,
                    open_timeout=self.config.connect_timeout_sec,
                    close_timeout=3,
                    max_size=4 * 1024 * 1024,
                ),
                timeout=self.config.connect_timeout_sec,
            )
            setup_payload = build_gemini_setup_payload(self.config)
            await self._send_json(setup_payload)

            async with asyncio.timeout(self.config.connect_timeout_sec):
                while True:
                    raw = await self._ws.recv()
                    msg = self._decode_message(raw)
                    if "error" in msg:
                        err = msg["error"]
                        detail = err.get("message") if isinstance(err, dict) else str(err)
                        raise RuntimeError(f"Gemini Live setup error: {detail}")
                    if "setupComplete" in msg:
                        break
        except Exception as exc:
            await self.close()
            safe_msg = scrub_secret(str(exc) or type(exc).__name__, self._api_key)
            raise RuntimeError(f"Gemini Live connection failed: {safe_msg}") from exc

        await self._queue.put(
            RealtimeConnected(
                provider=self.provider_id,
                model=self.model,
                sample_rate=self.output_sample_rate,
            )
        )
        self._recv_task = asyncio.create_task(self._receive_loop())
        if self.config.opening_prompt:
            await self.send_text(self.config.opening_prompt, end_of_turn=True)

    @staticmethod
    def _decode_message(raw: str | bytes) -> dict[str, Any]:
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else raw
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}

    async def _send_json(self, payload: dict[str, Any]) -> None:
        if self._closed or self._ws is None:
            return
        async with self._send_lock:
            if self._closed or self._ws is None:
                return
            await self._ws.send(json.dumps(payload))

    async def send_audio(self, pcm_16k: bytes) -> None:
        if self._closed or not pcm_16k:
            return
        encoded = base64.b64encode(pcm_16k).decode("ascii")
        await self._send_json(
            {
                "realtimeInput": {
                    "audio": {
                        "data": encoded,
                        "mimeType": "audio/pcm;rate=16000",
                    }
                }
            }
        )

    async def send_audio_end(self) -> None:
        if self._closed:
            return
        await self._send_json({"realtimeInput": {"audioStreamEnd": True}})

    async def send_text(self, text: str, *, end_of_turn: bool = True) -> None:
        if self._closed or not text.strip():
            return
        await self._send_json(
            {
                "clientContent": {
                    "turns": [{"role": "user", "parts": [{"text": text.strip()}]}],
                    "turnComplete": end_of_turn,
                }
            }
        )

    async def send_tool_results(self, responses: list[dict[str, Any]]) -> None:
        if self._closed or not responses:
            return
        await self._send_json({"toolResponse": {"functionResponses": responses}})

    async def _receive_loop(self) -> None:
        assert self._ws is not None
        try:
            async for raw in self._ws:
                if self._closed:
                    break
                msg = self._decode_message(raw)
                await self._handle_server_message(msg)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not self._closed:
                safe_msg = scrub_secret(str(exc) or type(exc).__name__, self._api_key)
                await self._queue.put(
                    RealtimeError(
                        code="gemini_live_stream_error",
                        message=f"Cloud voice connection error: {safe_msg}",
                        recoverable=True,
                    )
                )
        finally:
            await self._queue.put(None)

    async def _handle_server_message(self, msg: dict[str, Any]) -> None:
        if "error" in msg:
            err = msg["error"]
            detail = err.get("message") if isinstance(err, dict) else str(err)
            safe_msg = scrub_secret(str(detail), self._api_key)
            await self._queue.put(
                RealtimeError(
                    code="gemini_live_api_error",
                    message=f"Gemini Live API error: {safe_msg}",
                    recoverable=True,
                )
            )
            return

        if "goAway" in msg:
            await self._queue.put(
                RealtimeError(
                    code="gemini_live_go_away",
                    message="Cloud voice session reset requested by server",
                    recoverable=True,
                )
            )
            return

        tool_call = msg.get("toolCall")
        if isinstance(tool_call, dict):
            calls = tool_call.get("functionCalls")
            if isinstance(calls, list) and calls:
                await self._queue.put(RealtimeToolCall(calls=[c for c in calls if isinstance(c, dict)]))

        server_content = msg.get("serverContent")
        if not isinstance(server_content, dict):
            return

        # Process ALL parts in modelTurn so audio chunks + inline text are never dropped.
        model_turn = server_content.get("modelTurn")
        if isinstance(model_turn, dict):
            parts = model_turn.get("parts")
            if isinstance(parts, list):
                for part in parts:
                    if not isinstance(part, dict):
                        continue
                    inline = part.get("inlineData") or part.get("inline_data")
                    if isinstance(inline, dict) and inline.get("data"):
                        pcm_bytes = base64.b64decode(inline["data"])
                        if pcm_bytes:
                            rate = _parse_pcm_rate(
                                inline.get("mimeType") or inline.get("mime_type"),
                                self.output_sample_rate,
                            )
                            await self._queue.put(
                                RealtimeAudioDelta(pcm=pcm_bytes, sample_rate=rate)
                            )

        interim_in = server_content.get("interimInputTranscription")
        if isinstance(interim_in, dict) and interim_in.get("text"):
            await self._queue.put(
                RealtimeTranscriptDelta(
                    role="user",
                    text=str(interim_in["text"]),
                    final=False,
                    language=interim_in.get("languageCode"),
                )
            )

        final_in = server_content.get("inputTranscription")
        if isinstance(final_in, dict) and final_in.get("text"):
            await self._queue.put(
                RealtimeTranscriptDelta(
                    role="user",
                    text=str(final_in["text"]),
                    final=True,
                    language=final_in.get("languageCode"),
                )
            )

        out_tr = server_content.get("outputTranscription")
        if isinstance(out_tr, dict) and out_tr.get("text"):
            await self._queue.put(
                RealtimeTranscriptDelta(
                    role="assistant",
                    text=str(out_tr["text"]),
                    final=True,
                    language=out_tr.get("languageCode"),
                )
            )

        if server_content.get("interrupted") is True:
            await self._queue.put(RealtimeInterrupted(reason="server_vad_interrupted"))

        if server_content.get("turnComplete") is True:
            await self._queue.put(
                RealtimeTurnComplete(interaction_status=server_content.get("interactionStatus"))
            )

    async def events(self) -> AsyncIterator[RealtimeEvent]:
        while True:
            event = await self._queue.get()
            if event is None:
                break
            yield event

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        task = self._recv_task
        self._recv_task = None
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()
            with contextlib.suppress(BaseException):
                await task
        ws = self._ws
        self._ws = None
        if ws is not None:
            with contextlib.suppress(BaseException):
                await ws.close()
        with contextlib.suppress(Exception):
            self._queue.put_nowait(None)


class GeminiLiveProvider:
    """Factory for Gemini Live API realtime voice sessions."""

    provider_id = "gemini_live"
    is_cloud = True
    label = "Gemini Live API (Cloud native audio)"

    def __init__(
        self,
        *,
        key_loader: Callable[[], str | None] | None = None,
        ws_connect: Any = None,
    ) -> None:
        self._key_loader = key_loader or reception_secrets_lookup
        self._ws_connect = ws_connect

    def create_session(self, config: RealtimeSessionConfig) -> GeminiLiveSession:
        api_key = self._key_loader() or ""
        return GeminiLiveSession(config, api_key=api_key, ws_connect=self._ws_connect)
