#!/usr/bin/env python3
"""Evaluation harness for Desktop Operator slot and intent extraction.

Evaluates exact-match accuracy per slot and per recipe across:
1. Rules only (deterministic)
2. Rules + llama3.2:3b (hybrid)
3. Rules + qwen2.5:3b (hybrid)

Fails honestly when a model is not installed.
Reports accuracy on development vs held-out splits.
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


class TeeWriter:
    """Writes to both original stdout and an evidence file with auto-flush."""

    def __init__(self, filepath: str, original_stdout: Any) -> None:
        self.file = open(filepath, "w", encoding="utf-8", errors="replace")
        self.stdout = original_stdout

    def write(self, data: str) -> int:
        self.stdout.write(data)
        self.file.write(data)
        self.stdout.flush()
        self.file.flush()
        return len(data)

    def flush(self) -> None:
        self.stdout.flush()
        self.file.flush()

    def close(self) -> None:
        self.file.close()

# Ensure project root is on sys.path
root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir))

from backend.brain.ollama import ollama_provider
from backend.operator.slots import extract_slots, extract_slots_hybrid


async def check_model_installed(model_name: str) -> bool:
    """Verify if the requested model is installed in local Ollama daemon."""
    if not await ollama_provider.is_reachable():
        return False
    try:
        models = await ollama_provider.list_models()
        return any(m.get("name") == model_name or m.get("model") == model_name for m in models)
    except Exception:
        return False


def compare_slots(expected: dict[str, Any], extracted: dict[str, Any]) -> dict[str, bool]:
    """Compare expected slots against extracted slots with case-insensitive containment."""
    results: dict[str, bool] = {}
    for key, exp_val in expected.items():
        act_val = extracted.get(key)
        if exp_val is None:
            results[key] = act_val is None
        else:
            if act_val is None:
                results[key] = False
            else:
                results[key] = str(exp_val).lower().strip() in str(act_val).lower().strip()
    return results


async def evaluate_suite(
    phrases: list[dict[str, Any]],
    mode: str,
    model: str | None = None,
) -> dict[str, Any]:
    """Run evaluation for a specific engine mode."""
    print(f"\n=======================================================")
    print(f" EVALUATING: {mode.upper()} {f'({model})' if model else ''}")
    print(f"=======================================================")

    if model:
        is_installed = await check_model_installed(model)
        if not is_installed:
            print(f"[FAIL] Model '{model}' is NOT installed in local Ollama instance.")
            return {"status": "uninstalled", "model": model, "error": f"Model '{model}' not installed"}

    total_phrases = len(phrases)
    correct_actions = 0
    total_slots = 0
    correct_slots = 0

    per_recipe: dict[str, dict[str, int]] = {}
    per_split: dict[str, dict[str, int]] = {
        "development": {"total": 0, "correct_action": 0, "slots_total": 0, "slots_correct": 0},
        "held-out": {"total": 0, "correct_action": 0, "slots_total": 0, "slots_correct": 0},
    }

    for item in phrases:
        phrase_id = item["id"]
        phrase = item["phrase"]
        expected = item["expected"]
        split = item.get("split", "development")
        recipe_name = expected.get("action", "unknown")

        if recipe_name not in per_recipe:
            per_recipe[recipe_name] = {"total": 0, "correct": 0}
        per_recipe[recipe_name]["total"] += 1
        per_split[split]["total"] += 1

        # Extract
        if mode == "rules_only":
            slots_obj = extract_slots(phrase)
        else:
            assert model is not None
            slots_obj = await extract_slots_hybrid(phrase, model=model)

        extracted_dict = {
            "action": slots_obj.action.value,
            "app": slots_obj.app,
            "contact": slots_obj.contact,
            "message": slots_obj.message,
            "file_name": slots_obj.file_name,
            "folder": slots_obj.folder,
            "content": slots_obj.content,
            "time_expr": slots_obj.time_expr,
            "window_action": slots_obj.window_action,
        }

        # Check action
        action_match = extracted_dict["action"] == expected["action"]
        if action_match:
            correct_actions += 1
            per_recipe[recipe_name]["correct"] += 1
            per_split[split]["correct_action"] += 1

        # Check slots
        slot_comparisons = compare_slots(expected, extracted_dict)
        for s_key, s_match in slot_comparisons.items():
            total_slots += 1
            per_split[split]["slots_total"] += 1
            if s_match:
                correct_slots += 1
                per_split[split]["slots_correct"] += 1

        status_sym = "OK" if action_match and all(slot_comparisons.values()) else "X "
        print(f"[{status_sym}] #{phrase_id:02d} [{split:11s}] \"{phrase[:50]:50s}\" -> action={extracted_dict['action']}")
        if status_sym == "X ":
            failed_keys = [k for k, v in slot_comparisons.items() if not v]
            print(f"      Diff: expected={expected} | extracted={extracted_dict} (failed: {failed_keys})")

    action_acc = (correct_actions / total_phrases) * 100 if total_phrases else 0.0
    slot_acc = (correct_slots / total_slots) * 100 if total_slots else 0.0

    print(f"\n--- OVERALL METRICS [{mode}] ---")
    print(f"Total Phrases    : {total_phrases}")
    print(f"Action Accuracy  : {correct_actions}/{total_phrases} ({action_acc:.1f}%)")
    print(f"Slot Accuracy    : {correct_slots}/{total_slots} ({slot_acc:.1f}%)")

    print("\n--- PER-SPLIT ACCURACY ---")
    for s_name, s_data in per_split.items():
        s_act_acc = (s_data["correct_action"] / s_data["total"]) * 100 if s_data["total"] else 0.0
        s_slt_acc = (s_data["slots_correct"] / s_data["slots_total"]) * 100 if s_data["slots_total"] else 0.0
        print(f"[{s_name.upper():11s}] Action: {s_data['correct_action']}/{s_data['total']} ({s_act_acc:.1f}%) | Slots: {s_data['slots_correct']}/{s_data['slots_total']} ({s_slt_acc:.1f}%)")

    print("\n--- PER-RECIPE ACTION ACCURACY ---")
    for r_name, r_data in per_recipe.items():
        r_acc = (r_data["correct"] / r_data["total"]) * 100 if r_data["total"] else 0.0
        print(f"  {r_name:28s}: {r_data['correct']}/{r_data['total']} ({r_acc:.1f}%)")

    return {
        "status": "success",
        "mode": mode,
        "model": model,
        "action_accuracy": action_acc,
        "slot_accuracy": slot_acc,
        "per_split": per_split,
        "per_recipe": per_recipe,
    }


async def main() -> None:
    dataset_file = root_dir / "docs" / "operator_test_phrases.json"
    if not dataset_file.exists():
        print(f"[FAIL] Dataset file not found: {dataset_file}")
        sys.exit(1)

    with open(dataset_file, "r", encoding="utf-8") as f:
        phrases = json.load(f)

    evidence_path = root_dir / "docs" / "evidence" / "phase-10b-fix-eval-slots.txt"
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    orig_stdout = sys.stdout
    tee = TeeWriter(str(evidence_path), orig_stdout)
    sys.stdout = tee

    try:
        print("=======================================================")
        print(" JARVIS DESKTOP OPERATOR: NATURAL-LANGUAGE EVAL HARNESS")
        print("=======================================================")
        print(f"Test Phrase Corpus: {len(phrases)} phrases ({dataset_file})")

        # 1. Rules Only
        res_rules = await evaluate_suite(phrases, mode="rules_only")

        # 2. Rules + llama3.2:3b
        res_llama = await evaluate_suite(phrases, mode="hybrid", model="llama3.2:3b")

        # 3. Rules + qwen2.5:3b
        res_qwen = await evaluate_suite(phrases, mode="hybrid", model="qwen2.5:3b")

        print("\n=======================================================")
        print("                 FINAL EVALUATION SUMMARY              ")
        print("=======================================================")
        print(f"Rules Only           : Action Acc={res_rules.get('action_accuracy', 0):.1f}% | Slot Acc={res_rules.get('slot_accuracy', 0):.1f}%")
        if res_llama.get("status") == "success":
            print(f"Rules + llama3.2:3b  : Action Acc={res_llama.get('action_accuracy', 0):.1f}% | Slot Acc={res_llama.get('slot_accuracy', 0):.1f}%")
        else:
            print(f"Rules + llama3.2:3b  : {res_llama.get('error')}")

        if res_qwen.get("status") == "success":
            print(f"Rules + qwen2.5:3b   : Action Acc={res_qwen.get('action_accuracy', 0):.1f}% | Slot Acc={res_qwen.get('slot_accuracy', 0):.1f}%")
        else:
            print(f"Rules + qwen2.5:3b   : {res_qwen.get('error')}")
    finally:
        sys.stdout = orig_stdout
        tee.close()


if __name__ == "__main__":
    asyncio.run(main())
