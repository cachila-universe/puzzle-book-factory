#!/usr/bin/env python3
"""Rebuild interior PDFs for all books in the review queue.

Regenerates puzzles (same type/count) and rebuilds PDFs with the
latest margin and font-embedding fixes. Covers and metadata are
preserved as-is.

Usage:
    python scripts/rebuild_interiors.py [--dir output/review_queue/cluster_nurses_v1]
"""

import json
import math
import os
import random
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.generators.word_search import WordSearchGenerator
from src.generators.sudoku import (
    SudokuGenerator,
    WindowSudokuGenerator,
    StarSudokuGenerator,
    SamuraiSudokuGenerator,
)
from src.generators.maze import MazeGenerator
from src.generators.crossword import CrosswordGenerator
from src.layout.pdf_builder import PDFBuilder
from src.covers.identity import derive_tier_color


def generate_puzzles(
    puzzle_type: str,
    count: int,
    word_list: List[str],
    difficulty: Optional[str] = None,
    seed: int = 42,
) -> List[Dict]:
    """Generate puzzles of the specified type."""
    puzzles: List[Dict] = []
    difficulties = ["easy", "medium", "hard"]

    for i in range(count):
        pseed = seed + i
        diff = difficulty or difficulties[i % 3]
        try:
            if puzzle_type == "word_search":
                grid_size = 15
                if diff == "hard":
                    grid_size = 18
                elif diff == "easy":
                    grid_size = 12
                gen = WordSearchGenerator(grid_size=grid_size, seed=pseed)
                words_per = 15
                if diff == "hard":
                    words_per = 20
                elif diff == "easy":
                    words_per = 10
                start = (i * words_per) % max(1, len(word_list) - words_per)
                batch = word_list[start : start + words_per] or word_list[:words_per]
                puzzles.append(gen.generate(batch))

            elif puzzle_type == "sudoku":
                gen = SudokuGenerator(difficulty=diff, seed=pseed)
                puzzles.append(gen.generate())

            elif puzzle_type == "window_sudoku":
                gen = WindowSudokuGenerator(difficulty=diff, seed=pseed)
                puzzles.append(gen.generate())

            elif puzzle_type == "star_sudoku":
                gen = StarSudokuGenerator(difficulty=diff, seed=pseed)
                puzzles.append(gen.generate())

            elif puzzle_type == "samurai_sudoku":
                gen = SamuraiSudokuGenerator(difficulty=diff, seed=pseed)
                puzzles.append(gen.generate())

            elif puzzle_type == "maze":
                gen = MazeGenerator(seed=pseed)
                puzzles.append(gen.generate())

            elif puzzle_type == "crossword":
                gen = CrosswordGenerator(seed=pseed)
                words_per = 12
                start = (i * words_per) % max(1, len(word_list) - words_per)
                batch = word_list[start : start + words_per] or word_list[:words_per]
                puzzles.append(gen.generate(batch))

        except Exception as exc:
            print(f"    [WARN] Puzzle {i+1}/{count} failed: {exc}")

    return puzzles


def rebuild_book(book_dir: Path) -> bool:
    """Rebuild the interior PDF for a single book directory."""
    pd_path = book_dir / "puzzle_data.json"
    meta_path = book_dir / "metadata.json"
    interior_path = book_dir / "interior.pdf"

    if not pd_path.exists() or not meta_path.exists():
        print(f"  [SKIP] Missing puzzle_data.json or metadata.json")
        return False

    pd = json.loads(pd_path.read_text())
    meta = json.loads(meta_path.read_text())

    puzzle_type = pd.get("puzzle_type", "")
    total_puzzles = pd.get("total_puzzles", 100)
    word_list = pd.get("word_list", [])

    # Derive tier color and niche from directory name
    dir_name = book_dir.name
    # Extract niche: first part before puzzle type indicator
    niche = "nurses"  # Default from cluster name
    parent_name = book_dir.parent.name
    if parent_name.startswith("cluster_"):
        niche = parent_name.replace("cluster_", "").rsplit("_", 1)[0]

    tier_color = derive_tier_color(puzzle_type if puzzle_type != "combo" else "word_search")

    if puzzle_type == "combo":
        # Combo books: generate groups of different puzzle types
        types_in_combo = ["word_search", "sudoku", "maze", "crossword"]
        per_type = total_puzzles // len(types_in_combo)
        remainder = total_puzzles % len(types_in_combo)

        puzzle_groups: List[Tuple[str, List[Dict]]] = []
        for j, pt in enumerate(types_in_combo):
            ct = per_type + (1 if j < remainder else 0)
            if ct <= 0:
                continue
            puzzles = generate_puzzles(pt, ct, word_list)
            if puzzles:
                puzzle_groups.append((pt, puzzles))

        if not puzzle_groups:
            print(f"  [FAIL] No puzzles generated for combo")
            return False

        builder = PDFBuilder(
            output_path=str(interior_path),
            title=meta.get("title", "Puzzle Book"),
            author="SharpMind Press",
            tier_color=tier_color,
            puzzle_type="combo",
            niche=niche,
        )
        builder.build_combo(puzzle_groups, niche, metadata=meta)

    else:
        puzzles = generate_puzzles(puzzle_type, total_puzzles, word_list)
        if not puzzles:
            print(f"  [FAIL] No puzzles generated")
            return False

        builder = PDFBuilder(
            output_path=str(interior_path),
            title=meta.get("title", "Puzzle Book"),
            author="SharpMind Press",
            tier_color=tier_color,
            puzzle_type=puzzle_type,
            niche=niche,
        )
        builder.build(puzzles, puzzle_type, niche, metadata=meta)

    return True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Rebuild interior PDFs")
    parser.add_argument(
        "--dir",
        default="output/review_queue/cluster_nurses_v1",
        help="Directory containing book folders",
    )
    args = parser.parse_args()

    base = Path(args.dir)
    if not base.exists():
        print(f"Directory not found: {base}")
        sys.exit(1)

    book_dirs = sorted([d for d in base.iterdir() if d.is_dir() and (d / "puzzle_data.json").exists()])
    print(f"\nRebuilding {len(book_dirs)} interior PDFs in {base}\n")

    success = 0
    failed = 0
    for book_dir in book_dirs:
        print(f"  [{success+failed+1}/{len(book_dirs)}] {book_dir.name}...")
        try:
            if rebuild_book(book_dir):
                print(f"    ✅ Done")
                success += 1
            else:
                failed += 1
        except Exception as exc:
            print(f"    ❌ Error: {exc}")
            failed += 1

    print(f"\n{'='*50}")
    print(f"Rebuilt: {success}  Failed: {failed}  Total: {len(book_dirs)}")


if __name__ == "__main__":
    main()
