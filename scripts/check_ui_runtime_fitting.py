#!/usr/bin/env python3
"""Guard against reintroducing post-layout visual fitting in CORRODE."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app/src/main/java"
FORBIDDEN = {
    "addOnLayoutChangeListener": re.compile(r"\baddOnLayoutChangeListener\s*\("),
    "OnLayoutChangeListener": re.compile(r"\bOnLayoutChangeListener\b"),
    "addOnGlobalLayoutListener": re.compile(r"\baddOnGlobalLayoutListener\s*\("),
    "OnGlobalLayoutListener": re.compile(r"\bOnGlobalLayoutListener\b"),
    "doOnLayout": re.compile(r"\bdoOnLayout\s*\("),
    "doOnNextLayout": re.compile(r"\bdoOnNextLayout\s*\("),
}

violations = []
for path in sorted(SOURCE.rglob("*.kt")):
    source_text = path.read_text(encoding="utf-8")
    for label, pattern in FORBIDDEN.items():
        for match in pattern.finditer(source_text):
            line = source_text.count("\n", 0, match.start()) + 1
            violations.append(f"{path.relative_to(ROOT)}:{line}: forbidden runtime fitting API {label}")

if violations:
    print("\n".join(violations))
    sys.exit(1)

print("CORRODE runtime fitting guard passed: no post-layout fitting callbacks found.")
