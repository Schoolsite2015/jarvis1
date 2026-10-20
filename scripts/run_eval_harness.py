"""CLI driver for running Agent and Computer-Use Evaluation Harnesses."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

# Ensure workspace root is in sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.agent.eval_harness import eval_harness
from backend.computer_use.eval_harness import computer_use_eval_harness


async def main() -> None:
    parser = argparse.ArgumentParser(description="JARVIS Evaluation Harness Runner")
    parser.add_argument(
        "--agent",
        action="store_true",
        help="Run Phase 8 agent reliability scenario battery",
    )
    parser.add_argument(
        "--real-llm",
        action="store_true",
        help="Run agent planner with real configured Ollama model",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=5,
        help="Number of iterations per scenario (N>=5)",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Specific Ollama model name to evaluate",
    )
    parser.add_argument(
        "--computer-use",
        action="store_true",
        help="Run Phase 9 computer-use scenario battery",
    )
    parser.add_argument(
        "--live-apps",
        action="store_true",
        help="Include live app scenarios (Notepad UIA + Playwright form)",
    )

    args = parser.parse_args()

    if args.agent or args.real_llm:
        if args.real_llm:
            print(f"[*] Running Agent Eval Harness in --real-llm mode (N={args.runs})...")
            res = await eval_harness.run_real_llm_benchmark(
                runs_per_scenario=args.runs, model_name=args.model
            )
        else:
            import tempfile

            with tempfile.TemporaryDirectory() as tmp_dir:
                res = await eval_harness.run_all_scenarios(Path(tmp_dir))
        print(json.dumps(res, indent=2))

    if args.computer_use:
        print(f"[*] Running Computer-Use Eval Harness (live_apps={args.live_apps})...")
        res = await computer_use_eval_harness.run_all_scenarios(
            include_live_apps=args.live_apps
        )
        print(json.dumps(res, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
