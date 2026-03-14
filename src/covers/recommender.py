"""Cover recommender – suggests palette, style, and typography for a niche."""

from typing import Any, Dict, List, Optional

from ..utils.helpers import load_niches, load_palettes, get_niche_info


# Default fallback mappings when no specific recommendation is available
_STYLE_DEFAULTS = {
    "earthy": {
        "background_style": "gradient_earthy",
        "typography_style": "serif_classic",
        "suggestions": [
            "Use warm browns and greens for the background",
            "Consider a nature-related image or texture",
            "Keep typography clean and readable",
            "Add a subtle texture overlay for depth",
        ],
    },
    "warm": {
        "background_style": "gradient_warm",
        "typography_style": "serif_bold",
        "suggestions": [
            "Use rich reds, oranges, and golds",
            "A cozy, inviting feel works well",
            "Bold serif fonts complement warm palettes",
            "Add a decorative border for a classic look",
        ],
    },
    "cool": {
        "background_style": "gradient_cool",
        "typography_style": "sans_modern",
        "suggestions": [
            "Blues, teals, and aquas suggest calm and focus",
            "Clean sans-serif fonts pair well with cool tones",
            "Consider a water or sky-themed graphic element",
            "High contrast white text stands out beautifully",
        ],
    },
    "vibrant": {
        "background_style": "gradient_vibrant",
        "typography_style": "sans_bold",
        "suggestions": [
            "Bright, saturated colors draw attention on Amazon",
            "Bold, heavy fonts ensure title readability at thumbnail size",
            "High-energy design appeals to younger audiences",
            "Consider a fun graphic element or icon",
        ],
    },
    "calm": {
        "background_style": "gradient_calm",
        "typography_style": "sans_light",
        "suggestions": [
            "Soft lavenders, sage greens, and muted blues convey relaxation",
            "Light, clean typography feels approachable",
            "Minimalist design works well for wellness themes",
            "Add gentle decorative elements like dots or soft shapes",
        ],
    },
    "festive": {
        "background_style": "gradient_festive",
        "typography_style": "serif_decorative",
        "suggestions": [
            "Deep reds, forest greens, and golds for holiday feel",
            "Decorative serif or script fonts evoke festivity",
            "Snowflake or star graphic elements add seasonal charm",
            "Glitter or sparkle textures photograph beautifully",
        ],
    },
}


class CoverRecommender:
    """Recommends cover design settings for a given niche and puzzle type."""

    def __init__(self) -> None:
        try:
            self._palettes = load_palettes().get("palettes", {})
        except Exception:
            self._palettes = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def recommend(self, niche: str, puzzle_type: str) -> Dict[str, Any]:
        """Return a recommendation dict for the given niche and puzzle type.

        Returns:
            Dict with keys: palette, background_style, typography_style,
            suggestions, specific_recommendation.
        """
        niche_info = get_niche_info(niche) or {}
        cover_style = niche_info.get("cover_style", "calm")
        palette_name = self._pick_palette(niche, cover_style)

        style_info = _STYLE_DEFAULTS.get(cover_style, _STYLE_DEFAULTS["calm"])

        niche_display = niche.replace("_", " ").title()
        puzzle_display = puzzle_type.replace("_", " ").title()

        specific = (
            f"For a {niche_display} {puzzle_display} book, "
            f"the '{cover_style}' palette creates the right emotional tone. "
            "Ensure your title is clearly legible at thumbnail size (approx 160×250px). "
            "Test the cover design at small sizes before finalising."
        )

        return {
            "palette": palette_name,
            "background_style": style_info["background_style"],
            "typography_style": style_info["typography_style"],
            "suggestions": style_info["suggestions"],
            "specific_recommendation": specific,
        }

    def format_recommendation_md(
        self,
        recommendation: Dict[str, Any],
        niche: str,
        puzzle_type: str,
    ) -> str:
        """Return a Markdown-formatted recommendation string."""
        niche_display = niche.replace("_", " ").title()
        puzzle_display = puzzle_type.replace("_", " ").title()
        lines = [
            f"# Cover Recommendation: {niche_display} {puzzle_display}",
            "",
            f"**Recommended Palette:** `{recommendation['palette']}`",
            f"**Background Style:** `{recommendation['background_style']}`",
            f"**Typography Style:** `{recommendation['typography_style']}`",
            "",
            "## Design Suggestions",
            "",
        ]
        for suggestion in recommendation.get("suggestions", []):
            lines.append(f"- {suggestion}")
        lines += [
            "",
            "## Specific Recommendation",
            "",
            recommendation.get("specific_recommendation", ""),
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _pick_palette(self, niche: str, cover_style: str) -> str:
        """Return the best palette name for the niche."""
        # Check if any palette lists this niche as suitable
        for palette_name, palette_data in self._palettes.items():
            suitable = palette_data.get("suitable_for", [])
            if niche in suitable:
                return palette_name

        # Fall back to cover_style match
        if cover_style in self._palettes:
            return cover_style

        return "calm"
