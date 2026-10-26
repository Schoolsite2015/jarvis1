"""Command-line runner for hardware model benchmark."""

import asyncio
import json
import sys

from backend.brain.benchmark import HardwareBenchmark, save_benchmarks
from backend.brain.ollama import OllamaProvider


async def run_cli() -> None:
    target_model = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    provider = OllamaProvider()

    if not await provider.is_reachable():
        print("ERROR: Cannot connect to Ollama on 127.0.0.1:11434. Start with 'ollama serve'.")
        sys.exit(1)

    installed = await provider.list_models()
    model_names: list[str] = [str(m["name"]) for m in installed if m.get("name")]
    if not model_names:
        print("NO_MODELS: No models currently installed in Ollama. Run: ollama pull qwen3:0.6b")
        sys.exit(0)

    if target_model and target_model not in model_names:
        print(f"ERROR: Requested model '{target_model}' is not installed; no other model was tested.")
        sys.exit(1)
    models_to_test = [target_model] if target_model else model_names
    bench = HardwareBenchmark(provider)

    results = []
    print(f"\nBenchmarking {len(models_to_test)} installed model(s), CPU only. Load column is warm-up request time.\n")

    for m in models_to_test:
        print(f"--> Benchmarking: {m} (Load -> TTFT -> Tok/s -> Quality) ...", flush=True)
        try:
            res = await bench.run_benchmark(m)
            results.append(res.to_dict())
        except Exception as err:
            print(f"FAILED on {m}: {err}")

    # Output Structured Table
    print("\n" + "=" * 105)
    header = (
        f"{'MODEL':<18} | {'WARMUP':<8} | {'TTFT (s)':<8} | {'TOK/S':<8} "
        f"| {'RAM (GB)':<9} | {'QUAL':<5} | RECOMMENDATION"
    )
    print(header)
    print("-" * 105)
    for r in results:
        line = (
            f"{r['model_name']:<18} | {r['load_time_sec']:<8} | {r['ttft_sec']:<8} | "
            f"{r['tokens_per_sec']:<8} | {r['ram_peak_gb']:<9} | {r['quality_score']:<5} | "
            f"{r['recommendation']}"
        )
        print(line)
    print("=" * 105 + "\n")

    if not results:
        print("ERROR: No benchmark completed; previous results were preserved.")
        sys.exit(1)
    out_file = save_benchmarks(results)
    print(json.dumps(results, indent=2))
    print(f"Results successfully saved to: {out_file}")


def main() -> None:
    asyncio.run(run_cli())


if __name__ == "__main__":
    main()
