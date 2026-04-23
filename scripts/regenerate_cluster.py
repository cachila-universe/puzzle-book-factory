#!/usr/bin/env python3
"""Regenerate all books in a cluster with correct trim sizes and pricing.

Usage:
    python scripts/regenerate_cluster.py output/review_queue/cluster_nurses_v1

This script:
1. Reads each book's build_log.json to determine format (standard/large_print/travel)
2. Assigns correct trim_size and price based on the new strategy:
   - standard books  → 6×9,    $8.99  (combos $9.99, 50pz $6.99, 200pz $11.99)
   - large_print     → 8.5×11, $12.99
   - travel          → 6×9,    $7.99
   - hardcover       → 8.5×11, $19.99+
3. Updates metadata files (price.txt, trim_size.txt, build_log.json, metadata.json)
4. Regenerates interior PDF at the correct trim size
5. Regenerates cover PDF at the correct trim size
"""

import json
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from src.orchestrator import Orchestrator

# ── Size & pricing rules ─────────────────────────────────────────────
def determine_trim_and_price(build_log: dict) -> tuple:
    """Return (trim_size, price) based on format and puzzle_count."""
    fmt = build_log.get("format", "standard")
    puzzle_count = build_log.get("puzzle_count", 100)
    label = build_log.get("variant_label", "")

    if fmt == "large_print":
        return (8.5, 11.0), "12.99"
    elif fmt == "hardcover":
        if "Deluxe" in label or "combo" in build_log.get("puzzle_type", ""):
            return (8.5, 11.0), "24.99"
        return (8.5, 11.0), "19.99"
    elif fmt == "travel":
        return (6.0, 9.0), "9.99"
    else:
        # Standard — price by puzzle count and type
        if puzzle_count <= 50:
            return (6.0, 9.0), "9.99"
        elif puzzle_count >= 200:
            return (6.0, 9.0), "12.99"
        elif build_log.get("puzzle_type") == "combo":
            return (6.0, 9.0), "9.99"
        else:
            return (6.0, 9.0), "9.99"


def update_metadata_files(book_dir: Path, trim_size: tuple, price: str):
    """Update price.txt, trim_size.txt, build_log.json, metadata.json."""
    kdp_dir = book_dir / "kdp_upload_ready"

    # Update price.txt
    (kdp_dir / "price.txt").write_text(price, encoding="utf-8")

    # Write trim_size.txt
    (kdp_dir / "trim_size.txt").write_text(
        f"{trim_size[0]}x{trim_size[1]}", encoding="utf-8"
    )

    # Update build_log.json
    bl_path = kdp_dir / "build_log.json"
    if bl_path.exists():
        bl = json.loads(bl_path.read_text(encoding="utf-8"))
        bl["trim_size"] = list(trim_size)
        bl["price"] = price
        bl_path.write_text(json.dumps(bl, indent=2, default=str), encoding="utf-8")

    # Update metadata.json
    meta_path = book_dir / "metadata.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["trim_size"] = list(trim_size)
        meta["price"] = price
        meta_path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")

    # Update metadata_summary.txt — add trim size line if missing
    summary_path = kdp_dir / "metadata_summary.txt"
    if summary_path.exists():
        text = summary_path.read_text(encoding="utf-8")
        # Update price line
        lines = text.split("\n")
        new_lines = []
        trim_added = False
        for line in lines:
            if line.startswith("Price:"):
                new_lines.append(f"Price:       ${price}")
                if not trim_added:
                    new_lines.append(f"Trim Size:   {trim_size[0]} x {trim_size[1]} in")
                    trim_added = True
            elif line.startswith("Trim Size:"):
                new_lines.append(f"Trim Size:   {trim_size[0]} x {trim_size[1]} in")
                trim_added = True
            else:
                new_lines.append(line)
        summary_path.write_text("\n".join(new_lines), encoding="utf-8")


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/regenerate_cluster.py <cluster_dir>")
        print("  e.g. python scripts/regenerate_cluster.py output/review_queue/cluster_nurses_v1")
        sys.exit(1)

    cluster_dir = Path(sys.argv[1])
    if not cluster_dir.exists():
        print(f"ERROR: {cluster_dir} does not exist")
        sys.exit(1)

    # Collect all book directories
    book_dirs = []
    for entry in sorted(cluster_dir.iterdir()):
        if entry.is_dir() and (entry / "kdp_upload_ready" / "build_log.json").exists():
            book_dirs.append(entry)

    print(f"Found {len(book_dirs)} books in {cluster_dir.name}")
    print("=" * 70)

    # Phase 1: Update metadata for ALL books (fast)
    updates = []
    for book_dir in book_dirs:
        bl_path = book_dir / "kdp_upload_ready" / "build_log.json"
        bl = json.loads(bl_path.read_text(encoding="utf-8"))
        trim_size, price = determine_trim_and_price(bl)
        label = bl.get("variant_label", book_dir.name)

        old_price_path = book_dir / "kdp_upload_ready" / "price.txt"
        old_price = old_price_path.read_text(encoding="utf-8").strip() if old_price_path.exists() else "?"

        print(f"  {label:<55} {trim_size[0]}x{trim_size[1]}  ${old_price} → ${price}")

        update_metadata_files(book_dir, trim_size, price)
        updates.append((book_dir, bl, trim_size, price))

    print(f"\n✓ Metadata updated for {len(updates)} books")
    print()

    # Phase 2: Regenerate interiors and covers
    # This requires the orchestrator which needs Ollama + SDXL
    regen = input("Regenerate interior PDFs & covers at correct sizes? [y/N]: ").strip().lower()
    if regen != "y":
        print("Skipping PDF/cover regeneration.")
        print("To regenerate later, run the dashboard and use 'Regenerate Interior' / 'Regenerate Cover'.")
        return

    orchestrator = Orchestrator()
    errors = []
    for book_dir, bl, trim_size, price in updates:
        label = bl.get("variant_label", book_dir.name)
        fmt = bl.get("format", "standard")
        print(f"\n{'─'*60}")
        print(f"Regenerating: {label}")
        print(f"  Size: {trim_size[0]} x {trim_size[1]} in  |  Format: {fmt}  |  Price: ${price}")

        try:
            # Regenerate interior
            print("  → Interior PDF...", end="", flush=True)
            orchestrator.regenerate_interior(str(book_dir))
            print(" ✓")
        except Exception as e:
            print(f" ✗ ({e})")
            errors.append((label, "interior", str(e)))

        try:
            # Regenerate cover
            print("  → Cover PDF...", end="", flush=True)
            orchestrator.regenerate_cover(str(book_dir))
            print(" ✓")
        except Exception as e:
            print(f" ✗ ({e})")
            errors.append((label, "cover", str(e)))

    print(f"\n{'='*60}")
    print(f"Regeneration complete: {len(updates)} books processed")
    if errors:
        print(f"  {len(errors)} errors:")
        for label, phase, err in errors:
            print(f"    - {label} ({phase}): {err}")
    else:
        print("  All books regenerated successfully!")


if __name__ == "__main__":
    main()
