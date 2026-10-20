"""Hardware benchmark tool for local LLM inference on CPU."""

import json
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import psutil

from backend.brain.ollama import OllamaProvider
from backend.core.logging import get_logger

logger = get_logger("brain.benchmark")


class BenchmarkResult:
    """Benchmark metrics for a specific local model."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self.load_time_sec: float = 0.0
        self.ttft_sec: float = 0.0
        self.tokens_per_sec: float = 0.0
        self.total_tokens: int = 0
        self.total_duration_sec: float = 0.0
        self.ram_before_gb: float = 0.0
        self.ram_peak_gb: float = 0.0
        self.host_system_ram_gb: float = 0.0
        self.quality_score: int = 0  # 0 to 3
        self.quality_details: dict[str, Any] = {}
        self.recommendation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_name": self.model_name,
            "load_time_sec": round(self.load_time_sec, 2),
            "ttft_sec": round(self.ttft_sec, 3),
            "tokens_per_sec": round(self.tokens_per_sec, 2),
            "total_tokens": self.total_tokens,
            "total_duration_sec": round(self.total_duration_sec, 2),
            "ollama_process_rss_gb": round(self.ram_peak_gb, 3),
            "ollama_process_rss_mb": round(self.ram_peak_gb * 1024, 1),
            "host_system_ram_used_gb": round(self.host_system_ram_gb, 2),
            "ram_peak_gb": round(self.ram_peak_gb, 3),
            "quality_score": f"{self.quality_score}/3",
            "quality_details": self.quality_details,
            "recommendation": self.recommendation,
            "timestamp": datetime.now(UTC).isoformat(),
        }


class HardwareBenchmark:
    """Runs latency, throughput, memory, and quality probes on local Ollama models."""

    def __init__(self, provider: OllamaProvider | None = None) -> None:
        self.provider = provider or OllamaProvider()

    def _get_ollama_process_rss_gb(self) -> float:
        """Sum RSS (Resident Set Size) memory in GB across all active Ollama processes."""
        total_rss = 0
        for proc in psutil.process_iter(["name", "memory_info"]):
            try:
                name = (proc.info.get("name") or "").lower()
                if "ollama" in name:
                    mem_info = proc.info.get("memory_info")
                    if mem_info:
                        total_rss += mem_info.rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return round(total_rss / (1024**3), 3)

    async def run_benchmark(self, model_name: str) -> BenchmarkResult:
        """Execute complete benchmark for a model."""
        res = BenchmarkResult(model_name)
        res.ram_before_gb = self._get_ollama_process_rss_gb()
        res.host_system_ram_gb = psutil.virtual_memory().used / (1024**3)

        logger.info("Starting hardware benchmark for model: %s", model_name)

        # 1. Warm-up & Load Time
        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=120.0) as client:
            # Force Ollama to load model into memory
            load_resp = await client.post(
                f"{self.provider.base_url}/api/chat",
                json={
                    "model": model_name,
                    "messages": [{"role": "user", "content": "ping"}],
                    "stream": False,
                },
            )
            if load_resp.status_code != 200:
                raise RuntimeError(f"Failed to load model {model_name}: {load_resp.text}")
            res.load_time_sec = time.perf_counter() - t0

        # Peak Ollama process RSS measurement after model load into memory
        res.ram_peak_gb = self._get_ollama_process_rss_gb()
        res.host_system_ram_gb = psutil.virtual_memory().used / (1024**3)

        # 2. Latency & TTFT Probe
        probe_prompt = "Explain in four clear sentences what an operating system kernel does."
        tokens: list[str] = []
        first_token_time: float | None = None
        t_start = time.perf_counter()

        async with (
            httpx.AsyncClient(timeout=120.0) as client,
            client.stream(
                "POST",
                f"{self.provider.base_url}/api/chat",
                json={
                    "model": model_name,
                    "messages": [{"role": "user", "content": probe_prompt}],
                    "stream": True,
                    "options": {"temperature": 0.2, "num_ctx": 2048},
                },
            ) as stream_resp,
        ):
            async for line in stream_resp.aiter_lines():
                if not line:
                    continue
                if first_token_time is None:
                    first_token_time = time.perf_counter()
                data = json.loads(line)
                content = data.get("message", {}).get("content", "")
                if content:
                    tokens.append(content)
                if data.get("done", False):
                    break

        t_end = time.perf_counter()
        total_duration = t_end - t_start
        res.ttft_sec = (first_token_time - t_start) if first_token_time else 0.0
        res.total_tokens = len(tokens)
        res.total_duration_sec = total_duration
        generation_duration = (t_end - first_token_time) if first_token_time else total_duration
        res.tokens_per_sec = (len(tokens) / generation_duration) if generation_duration > 0 else 0.0

        # 3. Quality Probes
        score = 0
        details: dict[str, Any] = {}

        # Probe A: Instruction following
        resp_a = await self._simple_query(
            model_name, "Reply with ONLY the word OK and nothing else."
        )
        if "OK" in resp_a.strip().upper():
            score += 1
            details["instruction_following"] = "PASS"
        else:
            details["instruction_following"] = f"FAIL (Got: {resp_a[:40]})"

        # Probe B: JSON output
        resp_b = await self._simple_query(
            model_name,
            'Output ONLY a valid JSON object matching {"status": "ready"}. Do not add commentary.',
        )
        try:
            cleaned = resp_b.strip()
            if "{" in cleaned and "}" in cleaned:
                cleaned = cleaned[cleaned.find("{") : cleaned.rfind("}") + 1]
            parsed = json.loads(cleaned)
            if parsed.get("status") == "ready":
                score += 1
                details["json_validity"] = "PASS"
            else:
                details["json_validity"] = "PARTIAL (Valid JSON but wrong schema)"
        except Exception:
            details["json_validity"] = f"FAIL (Could not parse: {resp_b[:40]})"

        # Probe C: Hinglish handling
        resp_c = await self._simple_query(
            model_name, "Aap kaun ho aur aapka kaam kya hai? Answer in natural Hinglish."
        )
        # Check if response has Hinglish indicators (mix of Hindi romanized words)
        hinglish_words = ["main", "mera", "aap", "kaam", "sakta", "karta", "hoon", "hai"]
        has_hinglish = any(w in resp_c.lower() for w in hinglish_words)
        if has_hinglish:
            score += 1
            details["hinglish_probe"] = "PASS"
        else:
            details["hinglish_probe"] = "PARTIAL / ENGLISH ONLY"

        res.quality_score = score
        res.quality_details = details

        # 4. Formulate Recommendation based on real metrics on CPU
        if res.tokens_per_sec >= 20.0 and res.ttft_sec < 1.0:
            res.recommendation = "EXCELLENT for Fast Chat and Voice Interaction (CPU-lightweight)"
        elif res.tokens_per_sec >= 8.0:
            res.recommendation = "BALANCED candidate for General Assistant and Tool Calling"
        else:
            res.recommendation = "SLOW on CPU. Best reserved for Deep Reasoning or Background tasks"

        return res

    async def _simple_query(self, model_name: str, prompt: str) -> str:
        """Run a single non-streamed query."""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(
                    f"{self.provider.base_url}/api/chat",
                    json={
                        "model": model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": False,
                        "options": {"temperature": 0.1, "num_ctx": 1024},
                    },
                )
                if res.status_code == 200:
                    return str(res.json().get("message", {}).get("content", "")).strip()
        except Exception as err:
            logger.warning("Simple query error during benchmark: %s", err)
        return ""
