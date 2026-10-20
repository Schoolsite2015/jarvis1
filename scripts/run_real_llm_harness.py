"""Runner for Real LLM Agent Harness and Computer Use Scenarios.
Outputs unedited raw evidence to stdout.
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

# Unbuffered stdout for real-time tee output
sys.stdout.reconfigure(line_buffering=True)

# Add project root to path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.agent.eval_harness import eval_harness
from backend.computer_use.eval_harness import computer_use_eval_harness
from backend.tools.allowlist import allowlist_manager


async def main() -> None:
    print("=" * 70)
    print("   JARVIS REAL-LLM AGENT EVALUATION HARNESS BENCHMARK")
    print("=" * 70)
    print(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}")
    print(f"Python: {sys.version}")

    # Ensure test directories in allowlist
    temp_dir = Path("data/eval_workspace").resolve()
    temp_dir.mkdir(parents=True, exist_ok=True)
    allowlist_manager.allowlisted_folders.add(temp_dir)

    models_to_test = ["llama3.2:3b", "qwen2.5:3b"]

    for model in models_to_test:
        print("\n" + "#" * 60)
        print(f"### MODEL EVALUATION: {model} (5 runs per scenario)")
        print("#" * 60)

        t_start = time.monotonic()
        results = await eval_harness.run_real_llm_benchmark(
            runs_per_scenario=5,
            model_name=model,
        )
        total_duration = round(time.monotonic() - t_start, 2)

        print(f"\nModel: {results['model']}")
        print(f"Total Benchmark Duration: {total_duration}s")
        print("-" * 60)

        for sc in results["scenarios"]:
            print(f"\nScenario: {sc['scenario']}")
            print(f"Goal: {sc['goal']}")
            print(f"Plan Success Rate: {sc['plan_success_rate_pct']}%")
            print(f"E2E Execution Rate: {sc['e2e_execution_rate_pct']}%")
            print(f"Step Verification Rate: {sc['verification_rate_pct']}%")
            print(f"Heuristic Fallback Rate: {sc['heuristic_fallback_pct']}%")
            print("Run Details:")
            for r in sc["runs"]:
                print(
                    f"  Run #{r['run']}: valid_plan={r.get('valid')}, "
                    f"e2e_executed={r.get('e2e_executed')}, "
                    f"all_verified={r.get('all_verified')}, "
                    f"heuristic={r.get('used_heuristic_fallback')}, "
                    f"steps={r.get('step_count')}, latency={r.get('duration_ms')}ms"
                )

    print("\n" + "=" * 70)
    print("   REAL COMPUTER-USE SCENARIOS (NOTEPAD, PLAYWRIGHT, SENSITIVE HANDOFF)")
    print("=" * 70)

    # 1. Sensitive Auth / Password Handoff
    print("\n--- [Scenario 1/3] Sensitive Auth Detection & Password Handoff ---")
    auth_res = await computer_use_eval_harness.run_scenario_sensitive_auth_handoff()
    print(f"Passed: {auth_res['passed']}")
    print(f"Duration: {auth_res['duration_ms']}ms")
    print(f"Details: {json.dumps(auth_res['details'], indent=2)}")

    # 2. Playwright Local Page Form Interaction
    print("\n--- [Scenario 2/3] Playwright Local Form Automation ---")
    form_res = await computer_use_eval_harness.run_scenario_playwright_local_form()
    print(f"Passed: {form_res['passed']}")
    print(f"Duration: {form_res['duration_ms']}ms")
    print(f"Details: {json.dumps(form_res['details'], indent=2)}")

    # 3. Notepad UIA Roundtrip
    print("\n--- [Scenario 3/3] Notepad UIA Interaction & Verification ---")
    notepad_res = await computer_use_eval_harness.run_scenario_notepad_uia()
    print(f"Passed: {notepad_res['passed']}")
    print(f"Duration: {notepad_res['duration_ms']}ms")
    print(f"Details: {json.dumps(notepad_res['details'], indent=2)}")

    print("\n" + "=" * 70)
    print("   AGENT EVALUATION HARNESS COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
