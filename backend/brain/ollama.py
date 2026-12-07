"""Ollama client provider for local LLM inference."""

import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any, cast

import httpx

from backend.core.config import get_settings
from backend.core.logging import get_logger

logger = get_logger("brain.ollama")


@dataclass
class OllamaChatResponse:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0


class OllamaProviderError(Exception):
    """Raised when an Ollama interaction fails."""


class OllamaProvider:
    """Async provider interfacing with local Ollama service."""

    def __init__(self, base_url: str | None = None) -> None:
        self.settings = get_settings()
        self.base_url = (base_url or self.settings.brain.ollama_url).rstrip("/")
        self.timeout = httpx.Timeout(connect=3.0, read=120.0, write=10.0, pool=10.0)

    async def is_reachable(self) -> bool:
        """Check if Ollama server is running and accessible on loopback."""
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                res = await client.get(f"{self.base_url}/api/version")
                return res.status_code == 200
        except Exception:
            return False

    async def get_version(self) -> str | None:
        """Retrieve Ollama daemon version."""
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                res = await client.get(f"{self.base_url}/api/version")
                if res.status_code == 200:
                    return cast(str | None, res.json().get("version"))
        except Exception as err:
            logger.debug("Failed to retrieve Ollama version: %s", err)
        return None

    async def list_models(self) -> list[dict[str, Any]]:
        """List all models currently installed in the local Ollama library."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.get(f"{self.base_url}/api/tags")
                if res.status_code == 200:
                    return cast(list[dict[str, Any]], res.json().get("models", []))
                raise OllamaProviderError(f"HTTP {res.status_code}: {res.text}")
        except httpx.ConnectError as err:
            raise OllamaProviderError(
                "Ollama daemon is not reachable on 127.0.0.1:11434. Start with 'ollama serve'."
            ) from err
        except Exception as err:
            raise OllamaProviderError(f"Failed to list local models: {err}") from err

    async def warm_model(self, model: str, keep_alive: str | int = "15m") -> bool:
        """Best-effort model preload/pinning so CPU turns avoid cold reload delays."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(
                    f"{self.base_url}/api/chat",
                    json={"model": model, "messages": [], "keep_alive": keep_alive},
                )
                return res.status_code == 200
        except Exception as err:
            logger.debug("Ollama warm_model skipped for %s: %s", model, err)
            return False

    async def chat_stream(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        num_ctx: int = 4096,
        max_tokens: int | None = None,
        format: str | dict[str, Any] | None = None,
        keep_alive: str | int | None = None,
    ) -> AsyncGenerator[str, None]:
        """Stream chat tokens asynchronously from Ollama /api/chat."""
        url = f"{self.base_url}/api/chat"
        options: dict[str, Any] = {
            "temperature": temperature,
            "num_ctx": num_ctx,
        }
        if max_tokens is not None:
            options["num_predict"] = max_tokens

        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": True,
            "options": options,
        }
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        if model.startswith("qwen3"):
            payload["think"] = False
        if format is not None:
            payload["format"] = format

        try:
            async with (
                httpx.AsyncClient(timeout=self.timeout) as client,
                client.stream("POST", url, json=payload) as response,
            ):
                if response.status_code != 200:
                    err_text = await response.aread()
                    status = response.status_code
                    msg = err_text.decode("utf-8", errors="ignore")
                    raise OllamaProviderError(f"Ollama error (HTTP {status}): {msg}")

                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        message = data.get("message", {})
                        content = message.get("content", "")
                        if content:
                            yield content
                        if data.get("done", False):
                            break
                    except json.JSONDecodeError:
                        continue

        except httpx.ConnectError as err:
            raise OllamaProviderError(
                "Ollama is offline. Start the service by running 'ollama serve'."
            ) from err
        except Exception as err:
            logger.error("Ollama chat stream error: %s", err)
            raise OllamaProviderError(f"Ollama streaming failure: {err}") from err

    async def is_available(self) -> bool:
        """Check if Ollama server is running and accessible."""
        return await self.is_reachable()

    async def chat(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.7,
        num_ctx: int = 4096,
        max_tokens: int | None = None,
        format: str | dict[str, Any] | None = None,
        keep_alive: str | int | None = None,
    ) -> "OllamaChatResponse":
        """Non-streaming chat request aggregating tokens."""
        target_model: str = (
            model
            if model is not None
            else str(getattr(self.settings.brain, "default_model", "qwen2.5:3b"))
        )
        tokens: list[str] = []
        async for chunk in self.chat_stream(
            model=target_model,
            messages=messages,
            temperature=temperature,
            num_ctx=num_ctx,
            max_tokens=max_tokens,
            format=format,
            keep_alive=keep_alive,
        ):
            tokens.append(chunk)
        return OllamaChatResponse(
            content="".join(tokens),
            model=target_model,
            completion_tokens=len(tokens),
        )


ollama_provider = OllamaProvider()
