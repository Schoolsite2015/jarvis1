"""JARVIS Brain subsystem: Ollama local LLM provider, router, context, and benchmark."""

from backend.brain.benchmark import BenchmarkResult, HardwareBenchmark
from backend.brain.context import ContextBuilder
from backend.brain.ollama import OllamaProvider, OllamaProviderError
from backend.brain.router import ModelRole, ModelRoleConfig, ModelRouter

__all__ = [
    "BenchmarkResult",
    "ContextBuilder",
    "HardwareBenchmark",
    "ModelRole",
    "ModelRoleConfig",
    "ModelRouter",
    "OllamaProvider",
    "OllamaProviderError",
]
