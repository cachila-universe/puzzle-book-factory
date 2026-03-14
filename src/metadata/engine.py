"""Metadata engine – generates KDP metadata via Ollama with deterministic fallback."""

import json
import re
from typing import Any, Dict, List, Optional

import requests

from .templates import (
    FALLBACK_METADATA_TEMPLATES,
    get_metadata_prompt,
)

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
    ) -> None:
        self.ollama_host = ollama_host.rstrip("/")
        self.model = model
        self.fallback = fallback

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, niche: str, puzzle_type: str) -> Dict[str, Any]:
        """Return complete KDP metadata dict for the given niche and puzzle type.

        Tries Ollama first; falls back to deterministic templates when
        ``self.fallback`` is True or Ollama is unavailable.
        """
        prompt = get_metadata_prompt(niche, puzzle_type)
        metadata = self._call_ollama(prompt)

        if metadata is None or not self._validate_metadata(metadata):
            if self.fallback:
                metadata = self._get_fallback_metadata(niche, puzzle_type)
            else:
                raise RuntimeError(
                    "Ollama metadata generation failed and fallback is disabled"
                )

        metadata = self._enforce_character_limits(metadata)
        return metadata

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
            response = requests.post(url, json=payload, timeout=120)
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
        subtitle = template.get(
            "subtitle_template", "100 Puzzles for {niche} Fans"
        ).replace("{niche}", niche_display)
        description = template.get(
            "description_template", "A fun puzzle book for {niche} fans."
        ).replace("{niche}", niche_display)

        raw_keywords: List[str] = template.get("keywords_template", [])
        keywords = [k.replace("{niche}", niche_display.lower()) for k in raw_keywords]
        # Ensure exactly 7 keywords
        default_kw = [
            f"{niche_display.lower()} puzzle book",
            "puzzle book for adults",
            "activity book gift",
            "brain games",
            "puzzle book",
            f"{niche_display.lower()} gift",
            "fun puzzle book",
        ]
        while len(keywords) < 7:
            keywords.append(default_kw[len(keywords) % len(default_kw)])
        keywords = keywords[:7]

        categories: List[str] = template.get(
            "categories",
            [
                "Books > Humor & Entertainment > Puzzles & Games",
                "Books > Education & Reference > Puzzles & Games",
            ],
        )

        return {
            "title": title,
            "subtitle": subtitle,
            "description": description,
            "keywords": keywords,
            "categories": categories[:2],
            "price": template.get("price", "7.99"),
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
        result["price"] = str(result.get("price", "7.99"))

        return result
