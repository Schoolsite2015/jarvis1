"""JARVIS Brain subsystem: Ollama local LLM provider, router, context, and benchmark."""

from backend.brain.benchmark import BenchmarkResult, HardwareBenchmark
from backend.brain.context import ContextBuilder
from backend.brain.ollama import (
    OllamaChatResponse,
    OllamaProvider,
    OllamaProviderError,
    ollama_provider,
)
from backend.brain.router import ModelRole, ModelRoleConfig, ModelRouter

__all__ = [
    "BenchmarkResult",
    "ContextBuilder",
    "HardwareBenchmark",
    "ModelRole",
    "ModelRoleConfig",
    "ModelRouter",
    "OllamaChatResponse",
    "OllamaProvider",
    "OllamaProviderError",
    "ollama_provider",
]
