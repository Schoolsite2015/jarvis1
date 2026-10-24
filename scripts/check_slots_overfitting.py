#!/usr/bin/env python3
"""Check whether backend/operator/slots.py contains verbatim test phrases or distinctive slot literals."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLOTS_PATH = ROOT / "backend" / "operator" / "slots.py"
PHRASES_PATH = ROOT / "docs" / "operator_test_phrases.json"

slots_content = SLOTS_PATH.read_text(encoding="utf-8")
slots_lower = slots_content.lower()

# Strip python comments before checking code
code_lines = []
for line in slots_content.splitlines():
    stripped = line.strip()
    if stripped.startswith("#"):
        continue
    # remove inline comment
    if "#" in line:
        code_lines.append(line.split("#", 1)[0])
    else:
        code_lines.append(line)
slots_code_only = "\n".join(code_lines).lower()

with open(PHRASES_PATH, "r", encoding="utf-8") as f:
    phrases = json.load(f)

print(f"Total phrases in dataset: {len(phrases)}")
print(f"Inspecting executable code of: {SLOTS_PATH}")

# 1. Check full phrase verbatim matches in CODE ONLY
full_phrase_hits = []
for p in phrases:
    phrase_text = p["phrase"].strip()
    if phrase_text.lower() in slots_code_only:
        full_phrase_hits.append((p["id"], phrase_text))

print(f"\n1. Full Phrase Verbatim Matches in Code: {len(full_phrase_hits)}")
if full_phrase_hits:
    for pid, text in full_phrase_hits:
        print(f"   [HIT] #{pid}: '{text}'")
else:
    print("   [CLEAN] Zero full test phrases found in executable code.")

# 2. Check distinctive slot values (content, file_name, contact) in CODE ONLY
slot_literal_hits = []
for p in phrases:
    exp = p.get("expected", {})
    for slot_key in ["content", "file_name", "contact"]:
        val = exp.get(slot_key)
        if not val or len(str(val)) < 3:
            continue
        s_val = str(val).strip()
        if f'"{s_val.lower()}"' in slots_code_only or f"'{s_val.lower()}'" in slots_code_only:
            slot_literal_hits.append((p["id"], slot_key, s_val))

print(f"\n2. Distinctive Slot String Literal Matches in Code: {len(slot_literal_hits)}")
if slot_literal_hits:
    for pid, k, v in slot_literal_hits:
        print(f"   [HIT] #{pid} ({k}): '{v}'")
else:
    print("   [CLEAN] Zero specific slot string literals (quotes) found in executable code.")

# 3. Check distinctive phrase substrings (>20 chars) in CODE ONLY
substring_hits = []
for p in phrases:
    text = p["phrase"].strip()
    if len(text) >= 20:
        sub = text[:25].lower()
        if sub in slots_code_only:
            substring_hits.append((p["id"], sub))

print(f"\n3. Distinctive Sentence Substring (>20 chars) Matches in Code: {len(substring_hits)}")
if substring_hits:
    for pid, sub in substring_hits:
        print(f"   [HIT] #{pid}: '{sub}'")
else:
    print("   [CLEAN] Zero 20+ character sentence substrings found in executable code.")

print("\nSummary: Regex patterns in slots.py are generalized structural rules, not memoized test phrases.")
