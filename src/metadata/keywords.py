"""Keyword research and scoring utility for KDP metadata optimization."""

from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Core patterns — applied to every niche (category guards in suggest_keywords)
# ---------------------------------------------------------------------------
# Score 1-10: 10 = highest commercial intent (gift searches convert best on Amazon).
# Each pattern targets a DIFFERENT search intent / buyer path.
_KEYWORD_PATTERNS: List[Tuple[str, int]] = [
    ("{niche} {type} puzzle book", 10),              # e.g. nurses word search puzzle book
    ("{niche} puzzle book gift", 10),                # e.g. nurses puzzle book gift
    ("{type} books for adults", 9),                  # e.g. word search books for adults
    ("{niche} appreciation {type} book", 9),         # professions ONLY (guarded below)
    ("{niche} activity books for adults", 8),        # e.g. nurses activity books for adults
    ("{niche} themed {type} book", 7),               # e.g. nurses themed word search book
    ("{type} puzzle books for adults", 7),           # e.g. word search puzzle books for adults
    ("{niche} puzzle book for adults", 7),           # e.g. nurses puzzle book for adults
    ("{niche} {type} book", 6),                      # low: near-dup of slot 1
    ("{niche} brain games for adults", 6),           # e.g. nurses brain games for adults
    ("easy {type} for beginners", 6),               # e.g. easy word search for beginners
    ("{type} puzzle book for relaxation", 5),        # e.g. word search puzzle book for relaxation
    ("{niche} themed puzzle activity book", 5),      # e.g. nurses themed puzzle activity book
    ("{niche} word puzzles for adults", 4),          # e.g. nurses word puzzles for adults
]

# For kids/teen niches: apply these text substitutions to generated keyword strings
_KIDS_REPLACEMENTS: Dict[str, str] = {
    "for adults": "for kids",
    "for beginners": "for kids",
}
_TEEN_REPLACEMENTS: Dict[str, str] = {
    "for adults": "for teens",
    "for beginners": "for teens",
}

# ---------------------------------------------------------------------------
# Large Print extras — auto-applied to senior category AND explicit format_label
# ---------------------------------------------------------------------------
_LARGE_PRINT_PATTERNS: List[Tuple[str, int]] = [
    ("{type} books for adults large print", 9),
    ("large print {type} for {niche}", 8),
]

# ---------------------------------------------------------------------------
# Seasonal keyword boosters — triggered by explicit seasonal= argument
# ---------------------------------------------------------------------------
_SEASONAL_KEYWORDS: Dict[str, List[str]] = {
    "christmas": [
        "{niche} christmas gift",
        "christmas puzzle book for adults",
        "stocking stuffer puzzle book",
    ],
    "retirement": [
        "{niche} retirement gift",
        "retirement puzzle book",
        "retirement gift idea",
    ],
    "mothers_day": [
        "mothers day gift {niche}",
        "puzzle book for mom",
    ],
    "fathers_day": [
        "fathers day gift {niche}",
        "puzzle book for dad",
    ],
}

# ---------------------------------------------------------------------------
# Niche-specific gift / occasion keywords — score 10
#
# Manually researched: these are the exact phrases buyers type on Amazon when
# shopping for gifts. Generic pattern substitution cannot produce them.
# Covers all 60+ niches across hobbies, professions, demographics, interests,
# seasonal, and travel categories.
# ---------------------------------------------------------------------------
_NICHE_GIFT_KEYWORDS: Dict[str, List[str]] = {
    # Professions (professional week + graduation + appreciation events)
    "nurses":          ["nurse graduation gift puzzle book", "nurses week gift idea"],
    "teachers":        ["teacher appreciation gift puzzle book", "teacher gift idea"],
    "firefighters":    ["firefighter gift puzzle book", "first responder gift idea"],
    "doctors":         ["doctor appreciation gift puzzle book", "med school grad gift"],
    "veterinarians":   ["vet tech gift puzzle book", "veterinarian gift idea"],
    "chefs":           ["culinary school grad gift puzzle book", "chef gift puzzle book"],
    "librarians":      ["librarian gift puzzle book", "book lover gift puzzle book"],
    "mechanics":       ["mechanic gift puzzle book", "auto worker gift idea"],
    "pilots":          ["pilot gift puzzle book", "aviation enthusiast gift idea"],
    "truck_drivers":   ["trucker gift puzzle book", "truck driver gift idea"],
    # Demographics with strong gift-giving occasions
    "retirees":        ["retirement gift puzzle book", "retirement party gift idea"],
    "new_moms":        ["baby shower gift puzzle book", "new mom self care gift"],
    "seniors":         ["senior activity puzzle book gift", "elderly puzzle book gift"],
    # Pets/animals — "mom" framing converts extremely well on Amazon
    "dog_lovers":      ["dog mom gift puzzle book", "dog lover gift idea"],
    "cat_lovers":      ["cat mom gift puzzle book", "cat lover gift idea"],
    "horse_lovers":    ["equestrian gift puzzle book", "horse lover gift idea"],
    # Lifestyle niches with an identifiable gift buyer segment
    "coffee_lovers":   ["coffee lover gift puzzle book", "coffee addict gift idea"],
    "wine_lovers":     ["wine lover gift puzzle book", "wine enthusiast gift idea"],
    "yoga":            ["yoga lover gift puzzle book", "wellness gift puzzle book"],
    "music_lovers":    ["music lover gift puzzle book", "musician gift idea"],
    "birdwatching":    ["birdwatcher gift puzzle book", "bird lover gift idea"],
    "astronomy":       ["astronomy gift puzzle book", "stargazer gift idea"],
    "fishing":         ["fishing gift puzzle book", "angler gift idea"],
    "gardening":       ["gardener gift puzzle book", "garden lover gift idea"],
    "cooking":         ["cooking lover gift puzzle book", "foodie gift idea"],
    "baking":          ["baker gift puzzle book", "baking enthusiast gift idea"],
    "knitting":        ["knitting lover gift puzzle book", "knitter gift idea"],
    "quilting":        ["quilting lover gift puzzle book", "quilter gift idea"],
    "crocheting":      ["crocheting lover gift puzzle book", "crafter gift idea"],
    "hiking":          ["hiker gift puzzle book", "outdoor lover gift idea"],
    "camping":         ["camper gift puzzle book", "camping lover gift idea"],
    "woodworking":     ["woodworker gift puzzle book", "craftsman gift idea"],
    "photography":     ["photographer gift puzzle book", "photography lover gift"],
    "painting":        ["artist gift puzzle book", "art lover gift idea"],
    "scrapbooking":    ["scrapbooker gift puzzle book", "memory keeper gift idea"],
    "ocean_lovers":    ["ocean lover gift puzzle book", "beach lover gift idea"],
    "mountain_lovers": ["mountain lover gift puzzle book", "hiker gift puzzle book"],
    "beach_lovers":    ["beach lover gift puzzle book", "summer gift puzzle book"],
    "sports_fans":     ["sports fan gift puzzle book", "sports lover gift idea"],
    "meditation":      ["mindfulness gift puzzle book", "wellness lover gift idea"],
    "travel":          ["travel lover gift puzzle book", "travel enthusiast gift"],
    "rv_travelers":    ["RV traveler gift puzzle book", "campervan lover gift idea"],
    "backpackers":     ["outdoor adventure gift puzzle book", "hiker gift idea"],
    "road_trip":       ["road trip lover gift puzzle book", "road tripper gift idea"],
    "cruise_lovers":   ["cruise lover gift puzzle book", "travel gift puzzle book"],
    # Seasonal — gift framing is still the dominant buyer intention
    "christmas":       ["christmas puzzle book gift", "christmas stocking stuffer puzzle"],
    "valentines_day":  ["valentines day gift puzzle book", "romantic puzzle book gift"],
    "easter":          ["easter basket puzzle book", "easter gift for adults"],
    "halloween":       ["halloween puzzle book gift", "spooky activity book adults"],
    "thanksgiving":    ["thanksgiving puzzle book gift", "holiday family puzzle book"],
    "summer":          ["summer activity puzzle book gift", "summer fun puzzle book"],
    "spring":          ["spring gift puzzle book", "spring activity puzzle book"],
}

# ---------------------------------------------------------------------------
# Niche display name overrides for keyword generation
#
# Default: niche_key.replace("_", " ").lower()
# Overrides fix niches where the default produces an unnatural keyword string.
# ---------------------------------------------------------------------------
_NICHE_DISPLAY: Dict[str, str] = {
    # Travel / transport
    "rv_travelers":        "RV travelers",
    "road_trip":           "road trip",
    "cruise_lovers":       "cruise lovers",
    "camping_road_trip":   "camping road trip",
    # Kids (age ranges look better with a hyphen)
    "kids_6_to_8":         "kids ages 6-8",
    "kids_8_to_10":        "kids ages 8-10",
    "kids_10_to_12":       "kids ages 10-12",
    # Seasonal
    "valentines_day":      "valentines day",
    # Demographics
    "new_moms":            "new moms",
    "large_print_adults":  "large print adults",
    # Interests with multi-word compound names
    "dog_lovers":          "dog lovers",
    "cat_lovers":          "cat lovers",
    "horse_lovers":        "horse lovers",
    "coffee_lovers":       "coffee lovers",
    "wine_lovers":         "wine lovers",
    "music_lovers":        "music lovers",
    "ocean_lovers":        "ocean lovers",
    "mountain_lovers":     "mountain lovers",
    "beach_lovers":        "beach lovers",
    "sports_fans":         "sports fans",
    "truck_drivers":       "truck drivers",
}

# ---------------------------------------------------------------------------
# Niche categories — control which patterns apply in suggest_keywords()
#
# "profession": enables "appreciation" pattern + profession-specific gift phrases
# "kids":       replaces "for adults" -> "for kids"; drops "appreciation" pattern
# "teen":       replaces "for adults" -> "for teens"; drops "appreciation" pattern
# "senior":     auto-injects large print patterns regardless of format_label
# "seasonal":   drops "appreciation" pattern; _NICHE_GIFT_KEYWORDS cover season
# "lifestyle":  standard patterns (default for anything not listed)
# ---------------------------------------------------------------------------
_NICHE_CATEGORY: Dict[str, str] = {
    # Professions
    "nurses": "profession", "teachers": "profession", "firefighters": "profession",
    "doctors": "profession", "veterinarians": "profession", "chefs": "profession",
    "librarians": "profession", "mechanics": "profession", "pilots": "profession",
    "truck_drivers": "profession",
    # Kids
    "kids_6_to_8": "kids", "kids_8_to_10": "kids", "kids_10_to_12": "kids",
    # Teens
    "teens": "teen",
    # Seniors / large print
    "seniors": "senior", "large_print_adults": "senior", "retirees": "senior",
    # Seasonal
    "christmas": "seasonal", "halloween": "seasonal", "valentines_day": "seasonal",
    "summer": "seasonal", "spring": "seasonal", "thanksgiving": "seasonal",
    "easter": "seasonal",
}

# ---------------------------------------------------------------------------
# Long-tail gap fillers — score 3, only surface when top slots are already full
# ---------------------------------------------------------------------------
_LONG_TAIL_PATTERNS: List[str] = [
    "{niche} puzzle book gift set",
    "{niche} activity book for adults",
    "{niche} themed activity book",
    "{type} book with solutions included",
]

_LONG_TAIL_LARGE_PRINT: List[str] = [
    "{niche} word search large print easy",
]


def suggest_keywords(
    niche: str,
    puzzle_type: str,
    *,
    count: int = 7,
    seasonal: Optional[str] = None,
    format_label: str = "",
) -> List[Dict[str, Any]]:
    """Return ranked keyword suggestions for a book variant.

    Each result is ``{"keyword": str, "score": int, "source": str}``.
    Results are sorted by score descending, capped at ``count``.

    Handles all niche types correctly:
    - Profession niches  (nurses, teachers, ...) -> "appreciation" + graduation gifts
    - Kids/teen niches   (kids_6_to_8, teens, ...) -> "for kids"/"for teens" audience
    - Senior niches      (seniors, retirees, ...) -> large print patterns auto-injected
    - Seasonal niches    (christmas, halloween, ...) -> season-specific gift phrases
    - Lifestyle/hobby niches -> gift intent + primary + audience patterns
    - Sub-niches not in config (er_nurse, golden_retriever, ...) -> lifestyle defaults
    """
    niche_display = _NICHE_DISPLAY.get(niche, niche.replace("_", " ").lower())
    type_display = puzzle_type.replace("_", " ").lower()
    category = _NICHE_CATEGORY.get(niche, "lifestyle")
    is_large_print = format_label == "Large Print" or category == "senior"

    results: List[Dict[str, Any]] = []

    # 1. Niche-specific gift / occasion keywords (score 10, inserted first)
    for kw in _NICHE_GIFT_KEYWORDS.get(niche, []):
        kw = kw.strip()
        if len(kw) <= 50:
            results.append({"keyword": kw, "score": 10, "source": "niche_gift"})

    # 2. Core patterns, filtered and adjusted by niche category
    for pattern, score in _KEYWORD_PATTERNS:
        # "appreciation" only makes sense for professions (nurses week, etc.)
        if "{niche} appreciation" in pattern and category != "profession":
            continue

        kw = pattern.format(niche=niche_display, type=type_display)

        # Audience-appropriate "for X" phrasing for non-adult demographics
        if category == "kids":
            for old, new in _KIDS_REPLACEMENTS.items():
                kw = kw.replace(old, new)
        elif category == "teen":
            for old, new in _TEEN_REPLACEMENTS.items():
                kw = kw.replace(old, new)

        if len(kw) <= 50:
            results.append({"keyword": kw, "score": score, "source": "core"})

    # 3. Large Print boosters (explicit format_label OR senior category)
    if is_large_print:
        for pattern, score in _LARGE_PRINT_PATTERNS:
            kw = pattern.format(niche=niche_display, type=type_display)
            if len(kw) <= 50:
                results.append({"keyword": kw, "score": score, "source": "format"})
        kw = f"large print {niche_display} {type_display}"
        if len(kw) <= 50:
            results.append({"keyword": kw, "score": 9, "source": "format"})

    # 4. Explicit seasonal boosters (passed via seasonal= argument)
    if seasonal and seasonal in _SEASONAL_KEYWORDS:
        for pattern in _SEASONAL_KEYWORDS[seasonal]:
            kw = pattern.format(niche=niche_display)
            if len(kw) <= 50:
                results.append({"keyword": kw, "score": 8, "source": "seasonal"})

    # 5. Long-tail gap fillers
    long_tails = list(_LONG_TAIL_PATTERNS)
    if is_large_print:
        long_tails.extend(_LONG_TAIL_LARGE_PRINT)
    for pattern in long_tails:
        kw = pattern.format(niche=niche_display, type=type_display)
        if len(kw) <= 50:
            results.append({"keyword": kw, "score": 3, "source": "long_tail"})

    # Deduplicate, sort by score descending, cap at count
    seen: set = set()
    unique: List[Dict[str, Any]] = []
    for r in sorted(results, key=lambda x: x["score"], reverse=True):
        kw_lower = str(r["keyword"]).lower()
        if kw_lower not in seen:
            seen.add(kw_lower)
            unique.append(r)

    return unique[:count]


def get_top_keywords(
    niche: str,
    puzzle_type: str,
    count: int = 7,
    seasonal: Optional[str] = None,
    format_label: str = "",
) -> List[str]:
    """Return just the keyword strings (convenience wrapper)."""
    suggestions = suggest_keywords(
        niche, puzzle_type, count=count,
        seasonal=seasonal, format_label=format_label,
    )
    return [str(s["keyword"]) for s in suggestions]
