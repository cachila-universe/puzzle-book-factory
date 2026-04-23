#!/usr/bin/env python3
"""One-time script: fix problematic keywords in nurse cluster books."""
import json, sys
from pathlib import Path

cluster = Path("output/review_queue/cluster_nurses_v1")
fixed = 0
sys.stdout.write("Starting keyword fix...\n")
sys.stdout.flush()

for book_dir in sorted(cluster.iterdir()):
    if not book_dir.is_dir() or book_dir.name.startswith("."):
        continue

    kdp = book_dir / "kdp_upload_ready"
    kw_file = kdp / "keywords.txt"
    meta_file = book_dir / "metadata.json"

    if not kw_file.exists():
        continue

    # Parse existing keywords
    keywords = []
    for line in kw_file.read_text(encoding="utf-8").splitlines():
        clean = line.strip()
        if clean and clean[0].isdigit() and ". " in clean:
            clean = clean.split(". ", 1)[1].strip()
        if clean:
            keywords.append(clean)

    # Detect puzzle type from folder name
    name = book_dir.name
    if "combo" in name:
        ptype = "puzzle"
    elif "crossword" in name:
        ptype = "crossword"
    elif "maze" in name:
        ptype = "maze"
    elif "sudoku" in name:
        ptype = "sudoku"
    else:
        ptype = "word search"

    changed = False
    new_kw = []
    for kw in keywords:
        low = kw.lower()
        if "gifts for adults" in low:
            new_kw.append(f"nurse appreciation {ptype} book")
            changed = True
        elif "for seniors" in low:
            new_kw.append(kw.replace("for seniors", "for nurses"))
            changed = True
        elif low.endswith("gift book"):
            new_kw.append(f"nursing themed {ptype} book")
            changed = True
        else:
            new_kw.append(kw)

    if changed:
        # Write keywords.txt
        lines = [f"{i+1}. {kw}" for i, kw in enumerate(new_kw)]
        kw_file.write_text("\n".join(lines), encoding="utf-8")

        # Update metadata.json
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
                meta["keywords"] = new_kw
                meta_file.write_text(
                    json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
                )
            except Exception:
                pass

        fixed += 1
        print(f"  Fixed: {book_dir.name}")
        for i, (old, new) in enumerate(zip(keywords, new_kw)):
            if old != new:
                print(f'    {i+1}. "{old}" -> "{new}"')

print(f"\nDone: {fixed} books updated")
