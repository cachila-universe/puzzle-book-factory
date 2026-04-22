"""Metadata engine – generates KDP metadata via Ollama with deterministic fallback."""

import json
import logging
import random
import re
from typing import Any, Dict, List, Optional, Set

import requests

from .templates import (
    FALLBACK_METADATA_TEMPLATES,
    NICHE_CATEGORIES,
    get_metadata_prompt,
)
from .keywords import get_top_keywords

# KDP character limits
_KDP_LIMITS = {
    "title": 200,
    "subtitle": 200,
    "description": 4000,
    "keyword_each": 50,
}

_REQUIRED_FIELDS = {"title", "subtitle", "description", "keywords", "categories", "price"}


class MetadataEngine:
    """Generates KDP-compliant metadata using Ollama or deterministic fallback."""

    def __init__(
        self,
        ollama_host: str = "http://localhost:11434",
        model: str = "llama3",
        fallback: bool = True,
        banned_words: Optional[List[str]] = None,
    ) -> None:
        self.ollama_host = ollama_host.rstrip("/")
        self.model = model
        self.fallback = fallback
        self._banned: Set[str] = {w.lower() for w in (banned_words or [])}
        self._logger = logging.getLogger(__name__)
        self._session = requests.Session()
        # Fallback tracking
        self.used_fallback: bool = False
        self.ollama_available: bool = True

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, niche: str, puzzle_type: str) -> Dict[str, Any]:
        """Return complete KDP metadata dict for the given niche and puzzle type.

        Tries Ollama first; falls back to deterministic templates when
        ``self.fallback`` is True or Ollama is unavailable.
        """
        self.used_fallback = False  # Reset per call
        prompt = get_metadata_prompt(niche, puzzle_type)
        metadata = self._call_ollama(prompt)

        if metadata is None or not self._validate_metadata(metadata):
            if self.fallback:
                self.used_fallback = True
                metadata = self._get_fallback_metadata(niche, puzzle_type)
            else:
                raise RuntimeError(
                    "Ollama metadata generation failed and fallback is disabled"
                )

        metadata = self._enforce_character_limits(metadata)
        metadata = self._scrub_banned(metadata)
        return metadata

    def generate_title_variants(
        self,
        niche: str,
        puzzle_type: str,
        count: int = 3,
    ) -> List[Dict[str, str]]:
        """Generate multiple title/subtitle combinations for A/B testing.

        Returns a list of ``{"title": ..., "subtitle": ..., "variant_id": ...}``
        dicts sorted by predicted conversion strength.
        """
        niche_display = niche.replace("_", " ").title()
        pt_display = puzzle_type.replace("_", " ").title()
        template = FALLBACK_METADATA_TEMPLATES.get(
            puzzle_type, FALLBACK_METADATA_TEMPLATES.get("word_search", {})
        )

        # Pattern A: standard "Type for Niche"
        title_a = f"{pt_display} for {niche_display}"
        # Pattern B: benefit-led
        title_b = f"The Ultimate {pt_display} for {niche_display}"
        # Pattern C: count-led
        title_c = f"100 {pt_display} Puzzles for {niche_display}"

        subtitle_pool = template.get("subtitle_pool", [])
        if len(subtitle_pool) < count:
            subtitle_pool = subtitle_pool + [
                template.get("subtitle_template", "Puzzles That Keep Your Mind Sharp")
            ]

        variants = []
        titles = [title_a, title_b, title_c]
        for i in range(min(count, len(titles))):
            sub = subtitle_pool[i % len(subtitle_pool)].replace("{niche}", niche_display)
            variants.append({
                "title": titles[i],
                "subtitle": sub,
                "variant_id": f"{puzzle_type}_{niche}_v{i+1}",
            })

        return variants

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _call_ollama(self, prompt: str) -> Optional[Dict[str, Any]]:
        """Call Ollama and return parsed metadata dict, or None on failure."""
        try:
            url = f"{self.ollama_host}/api/generate"
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.7, "num_predict": 1024},
            }
            response = self._session.post(url, json=payload, timeout=60)
            response.raise_for_status()
            data = response.json()
            raw_text = data.get("response", "")
            return self._parse_ollama_response(raw_text)
        except Exception:
            return None

    def _parse_ollama_response(self, response: str) -> Optional[Dict[str, Any]]:
        """Extract and parse a JSON object from the Ollama response string."""
        # Try to find JSON block
        json_match = re.search(r"\{.*\}", response, re.DOTALL)
        if not json_match:
            return None
        try:
            data = json.loads(json_match.group())
            return data
        except json.JSONDecodeError:
            return None

    def _get_fallback_metadata(self, niche: str, puzzle_type: str) -> Dict[str, Any]:
        """Return deterministic fallback metadata from templates."""
        niche_display = niche.replace("_", " ").title()
        template = FALLBACK_METADATA_TEMPLATES.get(
            puzzle_type, FALLBACK_METADATA_TEMPLATES.get("word_search", {})
        )

        title = template.get("title_template", "{niche} Puzzle Book").replace(
            "{niche}", niche_display
        )
        # Strip redundant "Puzzle Book" if the type already describes itself
        title = title.replace(" Puzzle Book Book", " Book")

        # Rotate subtitle from pool if available
        subtitle_pool = template.get("subtitle_pool", [])
        if subtitle_pool:
            subtitle = random.choice(subtitle_pool).replace("{niche}", niche_display)
        else:
            subtitle = template.get(
                "subtitle_template", "Puzzles That Keep Your Mind Sharp"
            ).replace("{niche}", niche_display)

        # Rotate description from pool if available
        description_pool = template.get("description_pool", [])
        if description_pool:
            description = random.choice(description_pool).replace("{niche}", niche_display)
        else:
            description = template.get(
                "description_template", "A fun puzzle book for {niche} fans."
            ).replace("{niche}", niche_display)

        raw_keywords: List[str] = get_top_keywords(niche, puzzle_type, count=7)
        keywords = raw_keywords[:7]

        categories: List[str] = NICHE_CATEGORIES.get(
            niche,
            template.get(
                "categories",
                [
                    "Books > Humor & Entertainment > Puzzles & Games",
                    "Books > Education & Reference > Puzzles & Games",
                ],
            ),
        )
        # Override first category with puzzle-type-specific one if available
        type_cats = template.get("categories", [])
        if type_cats and categories:
            categories[0] = type_cats[0]

        return {
            "title": title,
            "subtitle": subtitle,
            "description": description,
            "keywords": keywords,
            "categories": categories[:2],
            "price": template.get("price", "9.99"),
        }

    def _validate_metadata(self, metadata: Any) -> bool:
        """Return True if all required fields are present and correctly typed."""
        if not isinstance(metadata, dict):
            return False
        if not _REQUIRED_FIELDS.issubset(metadata.keys()):
            return False
        if not isinstance(metadata.get("keywords"), list):
            return False
        if not isinstance(metadata.get("categories"), list):
            return False
        return True

    def _enforce_character_limits(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Truncate fields to comply with KDP character limits."""
        result = dict(metadata)
        result["title"] = str(result.get("title", ""))[:_KDP_LIMITS["title"]]
        result["subtitle"] = str(result.get("subtitle", ""))[:_KDP_LIMITS["subtitle"]]
        result["description"] = str(result.get("description", ""))[:_KDP_LIMITS["description"]]

        keywords = result.get("keywords", [])
        if isinstance(keywords, list):
            result["keywords"] = [
                str(k)[:_KDP_LIMITS["keyword_each"]] for k in keywords[:7]
            ]

        categories = result.get("categories", [])
        if isinstance(categories, list):
            result["categories"] = [str(c) for c in categories[:2]]

        # Normalize price to string
        result["price"] = str(result.get("price", "9.99"))

        return result

    def _scrub_banned(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Remove banned words from metadata text fields and keywords."""
        if not self._banned:
            return metadata
        result = dict(metadata)

        def _clean(text: str) -> str:
            """Replace banned words in free-text with empty string."""
            def _repl(m: re.Match) -> str:
                return "" if m.group(0).lower() in self._banned else m.group(0)
            return re.sub(r"\b[a-zA-Z]+\b", _repl, text).strip()

        for field in ("title", "subtitle", "description"):
            val = result.get(field)
            if isinstance(val, str):
                result[field] = _clean(val)

        # Drop any keyword that contains a banned word
        kws = result.get("keywords", [])
        if isinstance(kws, list):
            result["keywords"] = [
                k for k in kws
                if not self._banned.intersection(re.findall(r"[a-zA-Z]+", k.lower()))
            ]

        return result

    # ------------------------------------------------------------------
    # Variant-aware metadata
    # ------------------------------------------------------------------

    def generate_variant(
        self,
        niche: str,
        puzzle_type: str,
        *,
        difficulty: str | None = None,
        volume: int = 1,
        puzzle_count: int = 100,
        format_label: str = "",
        seasonal: str | None = None,
        sub_niche: str | None = None,
        combo_types: list | None = None,
        custom_label: str = "",
        price: str = "9.99",
    ) -> Dict[str, Any]:
        """Generate metadata adapted for a specific book variant.

        Tries Ollama first for a unique description and subtitle, then
        applies systematic variant modifiers (difficulty, volume, format,
        seasonal) on top. Falls back to deterministic templates if Ollama
        is unavailable.
        """
        self.used_fallback = False  # Reset per call
        effective_niche = sub_niche or niche
        effective_pt = puzzle_type if puzzle_type != "combo" else "word_search"

        # Attempt Ollama for unique per-book description and subtitle.
        # Title and structural modifiers (volume, format, difficulty) are
        # always applied systematically after, so Ollama only enriches the
        # free-text fields that benefit most from AI uniqueness.
        ollama_meta: Optional[Dict[str, Any]] = None
        try:
            prompt = get_metadata_prompt(effective_niche, effective_pt)
            ollama_meta = self._call_ollama(prompt)
            if ollama_meta and not self._validate_metadata(ollama_meta):
                ollama_meta = None
        except Exception:
            ollama_meta = None

        if ollama_meta is None:
            self.used_fallback = True

        base = self._get_fallback_metadata(effective_niche, effective_pt)

        niche_display = effective_niche.replace("_", " ").title()
        pt_display = puzzle_type.replace("_", " ").title()

        # ── Build title ──────────────────────────────────────────────
        # Map puzzle types to clean title suffixes (avoid redundant "Puzzle Book")
        _TYPE_SUFFIX = {
            "word_search": "Word Search",
            "sudoku": "Sudoku",
            "crossword": "Crossword Book",
            "maze": "Maze Book",
            "window_sudoku": "Window Sudoku",
            "star_sudoku": "Star Sudoku",
            "samurai_sudoku": "Samurai Sudoku",
        }
        if custom_label:
            title = custom_label
        elif puzzle_type == "combo":
            type_names = " & ".join(t.replace("_", " ").title() for t in (combo_types or []))
            title = f"Brain Games for {niche_display}: {type_names}"
        else:
            suffix = _TYPE_SUFFIX.get(puzzle_type, f"{pt_display} Puzzle Book")
            title = f"{suffix} for {niche_display}"

        # Only append volume suffix when no custom_label was given.
        # cluster_builder already embeds "Vol. N" in the label, so appending
        # again would produce "Word Search for Nurses Vol. 2 Vol. 2".
        if volume > 1 and not custom_label:
            title += f" Vol. {volume}"
        # Only prepend format_label when no custom_label was given.
        # cluster_builder already embeds the format prefix in the label, so
        # prepending again would produce "Large Print Large Print ...".
        if format_label and not custom_label:
            title = f"{format_label} {title}"
        # Only append seasonal suffix when no custom_label was given.
        # cluster_builder already embeds the edition label in variant.label.
        if seasonal and not custom_label:
            title += f": {seasonal.replace('_', ' ').title()} Edition"

        # ── Build subtitle ───────────────────────────────────────────
        count_str = str(puzzle_count)
        if difficulty:
            diff_label = difficulty.title()
            subtitle = (
                f"{count_str} {diff_label} {pt_display} Puzzles With Full Solutions "
                f"— For {niche_display}"
            )
        elif puzzle_type == "combo":
            subtitle = (
                f"{count_str} Mixed Puzzles With Full Solutions "
                f"— Word Search, Sudoku, Mazes & More"
            )
        else:
            # Prefer Ollama subtitle when no systematic override applies
            raw_sub = (
                ollama_meta.get("subtitle", "") if ollama_meta else ""
            ) or base["subtitle"]
            subtitle = str(raw_sub)
            # Patch in correct count
            for old_count in ["100", "50", "200"]:
                subtitle = subtitle.replace(old_count, count_str, 1)

        if format_label:
            subtitle = subtitle.replace("Puzzles", f"{format_label} Puzzles", 1)

        # ── Build description ────────────────────────────────────────
        # Prefer Ollama description for uniqueness; fall back to template.
        desc = (
            str(ollama_meta.get("description", "")) if ollama_meta else ""
        ) or base["description"]
        desc = desc.replace("100", count_str)
        if difficulty:
            desc = desc.replace(
                "puzzles across three difficulty levels: Easy, Medium, and Hard",
                f"{difficulty.lower()} puzzles designed for {difficulty.lower()}-level solvers",
            )
        if seasonal:
            desc += (
                f" This special {seasonal.replace('_', ' ').title()} Edition makes "
                f"a perfect holiday gift!"
            )
        if format_label == "Large Print":
            desc += " Features extra-large print for maximum readability."

        # ── Build keywords (use research engine) ─────────────────────
        kw = get_top_keywords(
            effective_niche, puzzle_type,
            count=7, seasonal=seasonal, format_label=format_label,
        )
        if len(kw) < 7:
            # Pad with base fallback keywords
            for bkw in base["keywords"]:
                if bkw not in kw:
                    kw.append(bkw)
                if len(kw) >= 7:
                    break
        kw = kw[:7]

        result = {
            "title": title,
            "subtitle": subtitle,
            "description": desc,
            "keywords": kw,
            "categories": base["categories"],
            "price": price,
        }
        return self._enforce_character_limits(result)
