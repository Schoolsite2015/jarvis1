"""Hardware benchmark tool for local LLM inference on CPU."""

import json
import os
import re
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import psutil

from backend.brain.ollama import OllamaProvider
from backend.core.config import get_settings
from backend.core.logging import get_logger
from backend.security.kill_switch import kill_switch

logger = get_logger("brain.benchmark")


def latest_benchmark_path() -> Path:
    return get_settings().paths.data_dir / "benchmarks" / "latest_benchmark.json"


def save_benchmarks(results: list[dict[str, Any]]) -> Path:
    """Atomically retain completed measurements outside the source checkout."""
    target = latest_benchmark_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                     suffix=".tmp", delete=False) as output:
        temporary = Path(output.name)
        json.dump(results, output, indent=2)
    try:
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return target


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
            "measurement_source": "ollama_eval_metrics",
            "execution_mode": "cpu",
            "memory_measurement": "sampled_process_rss",
            "timestamp": datetime.now(UTC).isoformat(),
        }


class HardwareBenchmark:
    """Runs latency, throughput, memory, and quality probes on local Ollama models."""

    def __init__(self, provider: OllamaProvider | None = None) -> None:
        self.provider = provider or OllamaProvider()

    @staticmethod
    def _check_cancelled() -> None:
        if kill_switch.is_halted:
            raise RuntimeError("Benchmark cancelled by emergency stop")

    def _payload(self, model: str, prompt: str, *, stream: bool, limit: int) -> dict[str, Any]:
        return {"model": model, "messages": [{"role": "user", "content": prompt}],
                "stream": stream, "think": False,
                "options": {"temperature": 0, "num_ctx": 2048,
                            "num_predict": limit, "num_gpu": 0}}

    def _get_ollama_process_rss_gb(self) -> float:
        """Sample service and descendant runners; runner names vary by Ollama version."""
        processes: dict[int, dict[str, Any]] = {}
        for proc in psutil.process_iter(["pid", "ppid", "name", "memory_info"]):
            try:
                processes[proc.pid] = proc.info
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        family = {pid for pid, info in processes.items() if "ollama" in (info.get("name") or "").lower()}
        while True:
            descendants = {pid for pid, info in processes.items() if info.get("ppid") in family}
            expanded = family | descendants
            if expanded == family:
                break
            family = expanded
        total_rss = sum(processes[pid]["memory_info"].rss for pid in family if processes[pid].get("memory_info"))
        return round(float(total_rss) / (1024**3), 3)

    async def run_benchmark(self, model_name: str) -> BenchmarkResult:
        """Execute complete benchmark for a model."""
        self._check_cancelled()
        installed = await self.provider.list_models()
        if model_name not in {entry.get("name") for entry in installed}:
            raise ValueError(f"Model '{model_name}' is not installed; no model was downloaded or substituted")
        res = BenchmarkResult(model_name)
        res.ram_before_gb = self._get_ollama_process_rss_gb()
        res.host_system_ram_gb = psutil.virtual_memory().used / (1024**3)

        logger.info("Starting hardware benchmark for model: %s", model_name)

        # Warm-up request duration includes prompt processing; it is not a cold-load claim.
        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=120.0) as client:
            # Force Ollama to load model into memory
            load_resp = await client.post(
                f"{self.provider.base_url}/api/chat",
                json=self._payload(model_name, "Reply OK.", stream=False, limit=1),
            )
            if load_resp.status_code != 200:
                raise RuntimeError(f"Failed to load model {model_name}: {load_resp.text}")
            res.load_time_sec = time.perf_counter() - t0
        self._check_cancelled()

        # Peak Ollama process RSS measurement after model load into memory
        res.ram_peak_gb = self._get_ollama_process_rss_gb()
        res.host_system_ram_gb = psutil.virtual_memory().used / (1024**3)

        # 2. Latency & TTFT Probe
        probe_prompt = "Explain in four clear sentences what an operating system kernel does."
        first_token_time: float | None = None
        final: dict[str, Any] | None = None
        t_start = time.perf_counter()

        async with (
            httpx.AsyncClient(timeout=120.0) as client,
            client.stream(
                "POST",
                f"{self.provider.base_url}/api/chat",
                json=self._payload(model_name, probe_prompt, stream=True, limit=160),
            ) as stream_resp,
        ):
            stream_resp.raise_for_status()
            async for line in stream_resp.aiter_lines():
                self._check_cancelled()
                if not line:
                    continue
                data = json.loads(line)
                if data.get("error"):
                    raise RuntimeError(f"Ollama benchmark unavailable: {data['error']}")
                content = data.get("message", {}).get("content", "")
                if content and first_token_time is None:
                    first_token_time = time.perf_counter()
                if data.get("done", False):
                    final = data
                    break

        t_end = time.perf_counter()
        total_duration = t_end - t_start
        if final is None or first_token_time is None:
            raise RuntimeError("Benchmark unavailable: stream ended without completed visible text")
        count, duration_ns = final.get("eval_count"), final.get("eval_duration")
        if type(count) is not int or type(duration_ns) is not int or count <= 0 or duration_ns <= 0:
            raise RuntimeError("Benchmark unavailable: Ollama did not provide valid output token counts/timing")
        res.ttft_sec = first_token_time - t_start
        res.total_tokens = count
        res.total_duration_sec = total_duration
        res.tokens_per_sec = count / duration_ns * 1_000_000_000
        res.ram_peak_gb = max(res.ram_peak_gb, self._get_ollama_process_rss_gb())

        # 3. Quality Probes
        score = 0
        details: dict[str, Any] = {}

        # Probe A: Instruction following
        resp_a = await self._simple_query(
            model_name, "Reply with ONLY the word OK and nothing else."
        )
        if resp_a.strip() == "OK":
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
            parsed = json.loads(resp_b.strip())
            if parsed == {"status": "ready"}:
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
        has_hinglish = bool(set(re.findall(r"[a-z]+", resp_c.lower())) & set(hinglish_words))
        if has_hinglish:
            score += 1
            details["hinglish_probe"] = "PASS"
        else:
            details["hinglish_probe"] = "PARTIAL / ENGLISH ONLY"

        res.quality_score = score
        res.quality_details = details
        res.ram_peak_gb = max(res.ram_peak_gb, self._get_ollama_process_rss_gb())
        res.host_system_ram_gb = psutil.virtual_memory().used / (1024**3)

        # Latency guidance only. These three smoke probes do not certify model quality.
        if res.tokens_per_sec >= 20.0 and res.ttft_sec < 1.0:
            res.recommendation = "Low measured latency on this CPU; quality requires task-specific evaluation"
        elif res.tokens_per_sec >= 8.0:
            res.recommendation = "Usable measured generation speed; first-text latency and task quality still matter"
        else:
            res.recommendation = "Slow measured generation on this CPU; consider a smaller installed model"

        self._check_cancelled()
        save_benchmarks([res.to_dict()])
        return res

    async def _simple_query(self, model_name: str, prompt: str) -> str:
        """Run a single non-streamed query."""
        self._check_cancelled()
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                res = await client.post(
                    f"{self.provider.base_url}/api/chat",
                    json=self._payload(model_name, prompt, stream=False, limit=96),
                )
                if res.status_code == 200:
                    return str(res.json().get("message", {}).get("content", "")).strip()
        except Exception as err:
            logger.warning("Simple query error during benchmark: %s", err)
        return ""
