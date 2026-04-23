"""Cluster builder – generates 15-22 variant books for a single niche.

Each variant is a genuinely different product: different puzzle type, difficulty,
format, volume, combo mix, seasonal theme, or sub-niche.  All are KDP-compliant
and produce unique content via different random seeds.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# ── Sub-niche definitions ────────────────────────────────────────────
# Keys match niche keys in niches.yaml.  Each sub-niche has a display
# label and optional extra keywords for word-list enrichment.

SUB_NICHES: Dict[str, List[Dict[str, Any]]] = {
    "nurses": [
        {"key": "er_nurse", "label": "ER Nurse", "extra_keywords": ["emergency", "trauma", "critical"]},
        {"key": "pediatric_nurse", "label": "Pediatric Nurse", "extra_keywords": ["children", "pediatric", "neonatal"]},
        {"key": "travel_nurse", "label": "Travel Nurse", "extra_keywords": ["travel", "assignment", "agency"]},
    ],
    "teachers": [
        {"key": "math_teacher", "label": "Math Teacher", "extra_keywords": ["algebra", "calculus", "geometry"]},
        {"key": "kindergarten_teacher", "label": "Kindergarten Teacher", "extra_keywords": ["preschool", "abc", "colors"]},
        {"key": "high_school_teacher", "label": "High School Teacher", "extra_keywords": ["diploma", "prom", "senior"]},
    ],
    "firefighters": [
        {"key": "wildland_firefighter", "label": "Wildland Firefighter", "extra_keywords": ["wildfire", "hotshot", "forestry"]},
        {"key": "volunteer_firefighter", "label": "Volunteer Firefighter", "extra_keywords": ["volunteer", "community", "rural"]},
    ],
    "dog_lovers": [
        {"key": "puppy_lovers", "label": "Puppy Lover", "extra_keywords": ["puppy", "training", "teething"]},
        {"key": "golden_retriever", "label": "Golden Retriever", "extra_keywords": ["golden", "retriever", "loyal"]},
        {"key": "german_shepherd", "label": "German Shepherd", "extra_keywords": ["shepherd", "guard", "brave"]},
    ],
    "cat_lovers": [
        {"key": "kitten_lovers", "label": "Kitten Lover", "extra_keywords": ["kitten", "playful", "tiny"]},
        {"key": "black_cat", "label": "Black Cat", "extra_keywords": ["midnight", "panther", "sleek"]},
    ],
    "camping": [
        {"key": "rv_camping", "label": "RV Camping", "extra_keywords": ["motorhome", "hookup", "campground"]},
        {"key": "backcountry_camping", "label": "Backcountry Camping", "extra_keywords": ["wilderness", "survival", "remote"]},
    ],
    "fishing": [
        {"key": "fly_fishing", "label": "Fly Fishing", "extra_keywords": ["flyline", "nymph", "wading"]},
        {"key": "bass_fishing", "label": "Bass Fishing", "extra_keywords": ["largemouth", "smallmouth", "tournament"]},
    ],
    "gardening": [
        {"key": "vegetable_gardening", "label": "Vegetable Gardening", "extra_keywords": ["tomato", "squash", "harvest"]},
        {"key": "flower_gardening", "label": "Flower Gardening", "extra_keywords": ["roses", "tulips", "bouquet"]},
    ],
    "cooking": [
        {"key": "italian_cooking", "label": "Italian Cooking", "extra_keywords": ["pasta", "risotto", "marinara"]},
        {"key": "bbq_grilling", "label": "BBQ & Grilling", "extra_keywords": ["barbecue", "smoker", "ribs"]},
    ],
    "seniors": [
        {"key": "active_seniors", "label": "Active Senior", "extra_keywords": ["fitness", "yoga", "walking"]},
        {"key": "grandparents", "label": "Grandparent", "extra_keywords": ["grandchild", "stories", "cookies"]},
    ],
    "coffee_lovers": [
        {"key": "espresso_lovers", "label": "Espresso Lover", "extra_keywords": ["espresso", "doppio", "crema"]},
    ],
    "horse_lovers": [
        {"key": "western_riding", "label": "Western Riding", "extra_keywords": ["western", "rodeo", "cowboy"]},
    ],
}

# ── Seasonal pairings ────────────────────────────────────────────────
# Seasons that can be overlaid on any niche for gift editions.

SEASONAL_EDITIONS = [
    {"key": "christmas", "label": "Christmas Edition", "extra_keywords": ["christmas", "holiday", "gift"]},
    {"key": "retirement", "label": "Retirement Edition", "extra_keywords": ["retirement", "farewell", "celebrate"]},
]


# ── Variant spec ─────────────────────────────────────────────────────

# ── Children's content age ranges ────────────────────────────────────
CHILDREN_AGE_RANGES = {
    "4-8": {"label": "Ages 4–8", "max_grid": 10, "difficulty": "easy", "words_per": 8},
    "8-12": {"label": "Ages 8–12", "max_grid": 12, "difficulty": "easy", "words_per": 12},
}


@dataclass
class BookVariant:
    """Specification for one book variant within a niche cluster."""

    # Core
    puzzle_type: str                    # word_search | sudoku | maze | crossword | combo
    niche: str                          # Base niche key

    # Variant axes
    difficulty: Optional[str] = None    # easy | medium | hard  (sudoku / word_search)
    volume: int = 1                     # Volume number (1, 2, 3…)
    puzzle_count: int = 100             # 50 (slim), 100 (standard), 200 (premium)
    format: str = "standard"            # standard | large_print | travel
    seasonal: Optional[str] = None      # christmas | retirement | None
    sub_niche: Optional[str] = None     # Sub-niche key override
    combo_types: List[str] = field(default_factory=list)  # For combo books
    age_target: Optional[str] = None    # None (adult) | "4-8" | "8-12" — children's content flag
    trim_size: Tuple[float, float] = (6.0, 9.0)  # (width, height) inches — 6x9 default, 8.5x11 for large_print/hardcover

    # Display
    label: str = ""                     # Human-readable variant label
    price: str = "9.99"                 # Default for 6x9 B&W (printing ~$2.62, royalty ~$3.37 at 60%)

    # Ordering
    upload_order: int = 0               # Position in the upload queue (1 = upload first)

    # Series
    series_name: str = ""               # e.g. "SharpMind Press Nurses Puzzle Collection"
    series_description: str = ""        # Marketing blurb for the series

    # Generation
    seed_offset: int = 0                # Added to base seed for uniqueness

    def effective_niche(self) -> str:
        """Return sub-niche key if set, else base niche."""
        return self.sub_niche or self.niche

    def title_prefix(self) -> str:
        """Return the niche display portion of the title."""
        niche_display = self.effective_niche().replace("_", " ").title()
        return niche_display

    def format_label(self) -> str:
        """Return a human-readable format label."""
        labels = {"standard": "", "large_print": "Large Print", "travel": "Travel Size", "hardcover": "Hardcover"}
        return labels.get(self.format, "")


# ── Cluster plan builder ─────────────────────────────────────────────

def build_cluster_plan(
    niche: str,
    max_books: int = 27,
    include_seasonal: bool = True,
    include_sub_niches: bool = True,
    include_volumes: bool = True,
    include_difficulty: bool = True,
    include_formats: bool = True,
    include_combos: bool = True,
    include_page_tiers: bool = True,
    include_children: bool = True,
) -> List[BookVariant]:
    """Generate a list of BookVariant specs for a niche cluster.

    Returns up to ``max_books`` variants, prioritized by sales potential.
    The variants are ordered so the most important books come first,
    allowing you to build a subset if desired.
    """
    variants: List[BookVariant] = []
    seed = 0

    def _add(v: BookVariant) -> bool:
        if len(variants) >= max_books:
            return False
        v.seed_offset = seed + len(variants) * 1000
        v.upload_order = len(variants) + 1  # 1-based upload sequence
        niche_display = niche.replace('_', ' ').title()
        v.series_name = f"SharpMind Press {niche_display} Puzzle Collection"
        v.series_description = (
            f"The SharpMind Press {niche_display} Puzzle Collection is a curated series of "
            f"puzzle books designed for {niche_display.lower()} enthusiasts. Each volume features "
            f"professionally crafted puzzles with themed content, perfect for relaxation, "
            f"mental stimulation, and fun. Collect them all!"
        )
        variants.append(v)
        return True

    # ── Tier 1: Base puzzle types (4 books) — 6×9 ────────────────────
    _TYPE_LABEL = {
        "word_search": "Word Search",
        "sudoku": "Sudoku",
        "crossword": "Crossword",
        "maze": "Maze Book",
    }
    for pt in ["word_search", "sudoku", "crossword", "maze"]:
        _n = niche.replace('_', ' ').title()
        _tl = _TYPE_LABEL.get(pt, pt.replace('_', ' ').title())
        _add(BookVariant(
            puzzle_type=pt, niche=niche,
            trim_size=(6.0, 9.0), price="9.99",
            label=f"{_tl} for {_n}",
        ))

    # ── Tier 2: Difficulty variants (2 books) — 6×9 ──────────────────
    if include_difficulty:
        _add(BookVariant(
            puzzle_type="sudoku", niche=niche, difficulty="easy",
            puzzle_count=100, trim_size=(6.0, 9.0), price="9.99",
            label=f"Easy Sudoku for {niche.replace('_',' ').title()}",
        ))
        _add(BookVariant(
            puzzle_type="word_search", niche=niche, difficulty="hard",
            puzzle_count=100, trim_size=(6.0, 9.0), price="9.99",
            label=f"Challenging Word Search for {niche.replace('_',' ').title()}",
        ))

    # ── Tier 3: Large print (2-4 books) — 8.5×11 ────────────────────
    if include_formats:
        _add(BookVariant(
            puzzle_type="word_search", niche=niche, format="large_print",
            puzzle_count=50, trim_size=(8.5, 11.0), price="12.99",
            label=f"Large Print Word Search for {niche.replace('_',' ').title()}",
        ))
        _add(BookVariant(
            puzzle_type="sudoku", niche=niche, format="large_print",
            puzzle_count=50, trim_size=(8.5, 11.0), price="12.99",
            label=f"Large Print Sudoku for {niche.replace('_',' ').title()}",
        ))
        _add(BookVariant(
            puzzle_type="crossword", niche=niche, format="large_print",
            puzzle_count=50, trim_size=(8.5, 11.0), price="12.99",
            label=f"Large Print Crossword for {niche.replace('_',' ').title()}",
        ))
        _add(BookVariant(
            puzzle_type="maze", niche=niche, format="large_print",
            puzzle_count=50, trim_size=(8.5, 11.0), price="12.99",
            label=f"Large Print Maze Book for {niche.replace('_',' ').title()}",
        ))

    # ── Tier 4: Combo books (2 books) — 6×9 ──────────────────────────
    if include_combos:
        _add(BookVariant(
            puzzle_type="combo", niche=niche,
            combo_types=["word_search", "sudoku", "maze", "crossword"],
            puzzle_count=100, trim_size=(6.0, 9.0), price="9.99",
            label=f"Brain Games for {niche.replace('_',' ').title()}",
        ))
        _add(BookVariant(
            puzzle_type="combo", niche=niche,
            combo_types=["word_search", "maze"],
            puzzle_count=100, trim_size=(6.0, 9.0), price="9.99",
            label=f"Word Search & Mazes for {niche.replace('_',' ').title()}",
        ))

    # ── Tier 5: Volume 2 of top sellers (2 books) — 6×9 ─────────────
    if include_volumes:
        _add(BookVariant(
            puzzle_type="word_search", niche=niche, volume=2,
            trim_size=(6.0, 9.0), price="9.99",
            label=f"Word Search for {niche.replace('_',' ').title()}, Vol. 2",
        ))
        _add(BookVariant(
            puzzle_type="sudoku", niche=niche, volume=2,
            trim_size=(6.0, 9.0), price="9.99",
            label=f"Sudoku for {niche.replace('_',' ').title()}, Vol. 2",
        ))

    # ── Tier 6: Page count tiers (2 books) — 6×9 ─────────────────────
    if include_page_tiers:
        _add(BookVariant(
            puzzle_type="word_search", niche=niche,
            puzzle_count=50, trim_size=(6.0, 9.0), price="9.99",
            label=f"Word Search for {niche.replace('_',' ').title()}: 50 Puzzles",
        ))
        _add(BookVariant(
            puzzle_type="word_search", niche=niche,
            puzzle_count=200, trim_size=(6.0, 9.0), price="12.99",
            label=f"Word Search for {niche.replace('_',' ').title()}: Jumbo 200 Puzzles",
        ))

    # ── Tier 7: Seasonal editions (2 books) — 6×9 ──────────────────
    if include_seasonal:
        for se in SEASONAL_EDITIONS:
            _add(BookVariant(
                puzzle_type="word_search", niche=niche,
                seasonal=se["key"],
                trim_size=(6.0, 9.0), price="9.99",
                label=f"Puzzle Book for {niche.replace('_',' ').title()}: {se['label']}",
            ))

    # ── Tier 8: Sub-niche drilling (2-3 books) — 6×9 ────────────────
    if include_sub_niches:
        subs = SUB_NICHES.get(niche, [])
        for sub in subs[:3]:
            _add(BookVariant(
                puzzle_type="word_search", niche=niche,
                sub_niche=sub["key"],
                trim_size=(6.0, 9.0), price="9.99",
                label=f"Word Search for {sub['label']}",
            ))

    # ── Tier 9: Travel size (1 book) — 6×9 ──────────────────────────
    if include_formats:
        _add(BookVariant(
            puzzle_type="combo", niche=niche, format="travel",
            combo_types=["word_search", "sudoku", "maze"],
            puzzle_count=75, trim_size=(6.0, 9.0), price="9.99",
            label=f"Travel Puzzle Book for {niche.replace('_',' ').title()}",
        ))

    # ── Tier 10: Sudoku variations (2 books) — 6×9 ───────────────
    _add(BookVariant(
        puzzle_type="window_sudoku", niche=niche,
        puzzle_count=100, trim_size=(6.0, 9.0), price="9.99",
        label=f"Window Sudoku for {niche.replace('_',' ').title()}",
    ))
    _add(BookVariant(
        puzzle_type="star_sudoku", niche=niche,
        puzzle_count=100, trim_size=(6.0, 9.0), price="9.99",
        label=f"Star Sudoku for {niche.replace('_',' ').title()}",
    ))

    # ── Tier 13: Children's age-targeted editions (2-4 books) — 8.5×11 ─
    if include_children:
        for age_key, age_cfg in CHILDREN_AGE_RANGES.items():
            for pt in ["word_search", "maze"]:
                _tl2 = _TYPE_LABEL.get(pt, pt.replace('_', ' ').title())
                _add(BookVariant(
                    puzzle_type=pt, niche=niche,
                    age_target=age_key,
                    difficulty=age_cfg["difficulty"],
                    puzzle_count=50, trim_size=(8.5, 11.0), price="12.99",
                    label=f"{_tl2} for {niche.replace('_',' ').title()} Kids — {age_cfg['label']}",
                ))

    # ── Tier 14: Hardcover premium editions (2 books) — 8.5×11 ──────
    if include_formats:
        _add(BookVariant(
            puzzle_type="word_search", niche=niche, format="hardcover",
            puzzle_count=200, trim_size=(8.5, 11.0), price="19.99",
            label=f"Word Search for {niche.replace('_',' ').title()} — Hardcover Edition",
        ))
        _add(BookVariant(
            puzzle_type="combo", niche=niche, format="hardcover",
            combo_types=["word_search", "sudoku", "crossword", "maze"],
            puzzle_count=200, trim_size=(8.5, 11.0), price="24.99",
            label=f"Brain Games for {niche.replace('_',' ').title()} — Hardcover Deluxe",
        ))

    return variants


def print_cluster_plan(niche: str, variants: List[BookVariant]) -> str:
    """Return a formatted summary of the cluster plan."""
    lines = [
        f"\n{'═'*60}",
        f"  CLUSTER PLAN: {niche.replace('_',' ').upper()}",
        f"  {len(variants)} book(s)",
        f"{'═'*60}",
    ]

    tier_names = {
        (0, 4): "BASE PUZZLE TYPES",
        (4, 6): "DIFFICULTY VARIANTS",
        (6, 8): "LARGE PRINT FORMAT",
        (8, 10): "COMBO / VARIETY BOOKS",
        (10, 12): "VOLUME SERIES",
        (12, 14): "PAGE COUNT TIERS",
        (14, 16): "SEASONAL EDITIONS",
        (16, 19): "SUB-NICHE DRILLING",
        (19, 22): "TRAVEL FORMAT",
    }

    for (start, end), tier_name in tier_names.items():
        tier_variants = variants[start:end]
        if not tier_variants:
            continue
        lines.append(f"\n  ── {tier_name} ──")
        for i, v in enumerate(tier_variants, start=start + 1):
            fmt = f" [{v.format}]" if v.format != "standard" else ""
            diff = f" ({v.difficulty})" if v.difficulty else ""
            vol = f" Vol.{v.volume}" if v.volume > 1 else ""
            seasonal = f" [{v.seasonal}]" if v.seasonal else ""
            count = f" {v.puzzle_count}pz"
            lines.append(
                f"    {i:>2}. {v.label}{diff}{vol}{fmt}{seasonal}{count}  ${v.price}"
            )

    lines.append(f"\n{'═'*60}")
    return "\n".join(lines)
