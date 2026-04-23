"""Generate Gumroad square thumbnails for all existing books.

Usage:
    python scripts/generate_thumbnails.py
"""
import sys
from pathlib import Path

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.covers.generator import generate_gumroad_thumbnail

DIRS = [
    Path("output/review_queue"),
    Path("output/uploaded"),
]


def main():
    count = 0
    skipped = 0
    failed = 0

    for base in DIRS:
        if not base.exists():
            continue
        # Walk cluster folders → book folders
        for cluster in sorted(base.iterdir()):
            if not cluster.is_dir():
                continue
            for book_dir in sorted(cluster.iterdir()):
                if not book_dir.is_dir():
                    continue
                # Skip if not a book folder (no cover PNG present)
                cover_pngs = list(book_dir.glob("*_cover.png"))
                if not cover_pngs and not (book_dir / "cover.png").exists():
                    continue

                if (book_dir / "thumbnail.jpg").exists():
                    skipped += 1
                    continue

                try:
                    result = generate_gumroad_thumbnail(str(book_dir))
                    if result:
                        print(f"  OK  {book_dir.name}")
                        count += 1
                    else:
                        print(f"  SKIP {book_dir.name} (no cover PNG)")
                        skipped += 1
                except Exception as exc:
                    print(f"  FAIL {book_dir.name}: {exc}")
                    failed += 1

    print(f"\nDone: {count} generated, {skipped} skipped, {failed} failed")


if __name__ == "__main__":
    main()
