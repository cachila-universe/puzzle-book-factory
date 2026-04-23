#!/usr/bin/env python3
"""Regenerate covers for ALL books across all clusters (reuses existing SDXL art).

Usage:
    python scripts/regen_all_covers.py

This re-renders every cover with the current generator code (centering fixes, etc.)
without re-running SDXL. Each cover takes ~1-2 seconds.
"""

import json
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from src.orchestrator import Orchestrator


def main():
    review_queue = project_root / "output" / "review_queue"
    if not review_queue.exists():
        print(f"ERROR: {review_queue} does not exist")
        sys.exit(1)

    # Enumerate all book dirs across all clusters
    book_dirs = []
    for cluster_dir in sorted(review_queue.iterdir()):
        if not cluster_dir.is_dir() or not cluster_dir.name.startswith("cluster_"):
            continue
        for book_dir in sorted(cluster_dir.iterdir()):
            if book_dir.is_dir() and (book_dir / "kdp_upload_ready" / "build_log.json").exists():
                book_dirs.append(book_dir)

    print(f"Found {len(book_dirs)} books to regenerate covers for")
    print("=" * 60)

    orchestrator = Orchestrator()
    success = 0
    errors = []

    for i, book_dir in enumerate(book_dirs, 1):
        label = book_dir.name
        bl_path = book_dir / "kdp_upload_ready" / "build_log.json"
        try:
            bl = json.loads(bl_path.read_text(encoding="utf-8"))
            label = bl.get("variant_label", book_dir.name)
        except Exception:
            pass

        print(f"[{i}/{len(book_dirs)}] {label}...", end="", flush=True)
        try:
            orchestrator.regenerate_cover(str(book_dir))
            success += 1
            print(" OK")
        except Exception as e:
            errors.append((label, str(e)))
            print(f" FAIL: {e}")

    print(f"\n{'=' * 60}")
    print(f"Done: {success}/{len(book_dirs)} covers regenerated")
    if errors:
        print(f"\n{len(errors)} errors:")
        for label, err in errors:
            print(f"  - {label}: {err}")


if __name__ == "__main__":
    main()
