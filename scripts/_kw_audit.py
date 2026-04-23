"""Quick keyword audit — run with: python scripts/_kw_audit.py"""
import sys
sys.path.insert(0, ".")
from src.metadata.keywords import suggest_keywords

cases = [
    ("nurses",        "word_search"),   # profession
    ("dog_lovers",    "word_search"),   # lifestyle pet
    ("kids_6_to_8",   "word_search"),   # kids demographic
    ("teens",         "sudoku"),        # teen demographic
    ("seniors",       "word_search"),   # senior (auto large print)
    ("christmas",     "word_search"),   # seasonal
    ("camping",       "maze"),          # hobby (test_keyword_count uses this)
    ("rv_travelers",  "crossword"),     # travel + display override
    ("birdwatching",  "word_search"),   # hobby gift niche
    ("retirees",      "sudoku"),        # senior + gift occasion
]
for niche, ptype in cases:
    print(f"\n=== {niche} + {ptype} ===")
    kws = suggest_keywords(niche, ptype, count=7)
    for i, k in enumerate(kws, 1):
        score = k["score"]
        kw = k["keyword"]
        flag = " OVER50!" if len(kw) > 50 else ""
        print(f"  {i}. [{score:2d}] {kw!r}  ({len(kw)} chars){flag}")

