"""Cover identity system — derives tier colours, badges, and loads brand assets.

Reads ``config/cover_identity.yaml`` and provides:
- Colour derivation per puzzle type + variant modifier
- Badge rendering for the cover footer
- Logo loading
- Variant classification from a ``BookVariant`` dataclass
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from ..utils.helpers import get_project_root

# ── Config loader (cached) ───────────────────────────────────────────

_config_cache: Optional[Dict] = None


def _load_config() -> Dict:
    global _config_cache
    if _config_cache is not None:
        return _config_cache
    import yaml
    path = get_project_root() / "config" / "cover_identity.yaml"
    with open(path, "r", encoding="utf-8") as f:
        data: Dict = yaml.safe_load(f) or {}
    _config_cache = data
    return data


# ── Colour helpers ───────────────────────────────────────────────────

def hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    """Convert ``#RRGGBB`` to an ``(R, G, B)`` integer tuple."""
    hex_color = hex_color.lstrip("#")
    return (
        int(hex_color[0:2], 16),
        int(hex_color[2:4], 16),
        int(hex_color[4:6], 16),
    )


def rgb_to_hex(r: int, g: int, b: int) -> str:
    """Convert ``(R, G, B)`` integers to ``#RRGGBB``."""
    return f"#{r:02X}{g:02X}{b:02X}"


def shift_color(hex_color: str, percent: float) -> str:
    """Lighten (positive) or darken (negative) a hex colour by *percent*."""
    r, g, b = hex_to_rgb(hex_color)
    factor = percent / 100.0
    if factor >= 0:
        r = min(255, int(r + (255 - r) * factor))
        g = min(255, int(g + (255 - g) * factor))
        b = min(255, int(b + (255 - b) * factor))
    else:
        factor = abs(factor)
        r = max(0, int(r * (1 - factor)))
        g = max(0, int(g * (1 - factor)))
        b = max(0, int(b * (1 - factor)))
    return rgb_to_hex(r, g, b)


def hex_to_rgb_float(hex_color: str) -> Tuple[float, float, float]:
    """Convert ``#RRGGBB`` to ReportLab-style ``(0.0–1.0, 0.0–1.0, 0.0–1.0)``."""
    r, g, b = hex_to_rgb(hex_color)
    return (r / 255.0, g / 255.0, b / 255.0)


# ── Brand / layout getters ──────────────────────────────────────────

def get_brand() -> Dict[str, str]:
    """Return the ``brand`` section of cover_identity.yaml."""
    return _load_config()["brand"]


def get_layout() -> Dict[str, Any]:
    """Return the ``layout`` section of cover_identity.yaml."""
    return _load_config()["layout"]


def get_puzzle_type_config(puzzle_type: str) -> Dict[str, Any]:
    """Return ``{base_color, badge_label}`` for a puzzle type."""
    cfg = _load_config()["puzzle_types"]
    return cfg.get(puzzle_type, cfg.get("combo", {"base_color": "#F57F17", "badge_label": "PUZZLE BOOK"}))


def get_variant_modifier(variant_key: str) -> Dict[str, Any]:
    """Return the variant modifier dict (shade_shift, override, etc.)."""
    mods = _load_config().get("variant_modifiers", {})
    return mods.get(variant_key, mods.get("standard", {"shade_shift": 0}))


# ── Colour derivation ───────────────────────────────────────────────

def derive_tier_color(puzzle_type: str, variant_key: str = "standard") -> str:
    """Derive the header/footer tier colour for a given puzzle type + variant.

    Logic:
    1. If the variant modifier has an ``override`` colour → use it directly.
    2. Otherwise take the puzzle type's ``base_color`` and apply ``shade_shift``.
    """
    pt_cfg = get_puzzle_type_config(puzzle_type)
    mod = get_variant_modifier(variant_key)

    override = mod.get("override")
    if override:
        return override

    base = pt_cfg["base_color"]
    shift = mod.get("shade_shift", 0)
    if shift:
        return shift_color(base, shift)
    return base


def derive_badge_label(puzzle_type: str, variant_key: str = "standard") -> str:
    """Derive the badge text for a given puzzle type + variant.

    Combines optional prefix/suffix from the variant modifier with the
    puzzle type's base badge label.
    """
    pt_cfg = get_puzzle_type_config(puzzle_type)
    mod = get_variant_modifier(variant_key)

    base_label = pt_cfg.get("badge_label", puzzle_type.upper().replace("_", " "))
    prefix = mod.get("badge_prefix", "")
    suffix = mod.get("badge_suffix", "")

    parts = []
    if prefix:
        parts.append(prefix)
    parts.append(base_label)
    if suffix:
        parts.append(suffix)
    return " ".join(parts)


# ── Variant classification ──────────────────────────────────────────

def classify_variant(variant) -> str:
    """Map a ``BookVariant`` dataclass instance to a variant_modifier key.

    Checks axes in priority order (seasonal > format > difficulty > volume > page count).
    """
    if variant.seasonal:
        return variant.seasonal  # "christmas", "retirement"
    if variant.format == "large_print":
        return "large_print"
    if variant.format == "travel":
        return "travel"
    if variant.sub_niche:
        return "sub_niche"
    if variant.difficulty == "easy":
        return "easy"
    if variant.difficulty == "hard":
        return "hard"
    if variant.volume >= 3:
        return "volume_3"
    if variant.volume == 2:
        return "volume_2"
    if variant.puzzle_count <= 50:
        return "budget"
    if variant.puzzle_count >= 200:
        return "jumbo"
    return "standard"


# ── Badge rendering ─────────────────────────────────────────────────

def render_badge(
    width: int,
    height: int,
    label: str,
    bg_color: str,
    typography,
    font_size: int = 16,
) -> Image.Image:
    """Render a rounded badge image with the given label text.

    Badge uses the tier colour as background with white text — instantly
    signals the puzzle type on the bookshelf.

    Returns an RGBA image that can be pasted with transparency.
    """
    badge = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)

    bg_rgb = hex_to_rgb(bg_color)
    radius = min(height // 3, 12)
    draw.rounded_rectangle(
        [0, 0, width - 1, height - 1],
        radius=radius,
        fill=bg_rgb + (240,),
    )

    font = typography.get_font("bold", font_size)
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (width - tw) // 2
    ty = (height - th) // 2 - 2

    draw.text((tx, ty), label, font=font, fill=(255, 255, 255, 255))
    return badge


# ── Logo loading ────────────────────────────────────────────────────

def load_logo(variant: str = "white") -> Optional[Image.Image]:
    """Load a SharpMind Press logo asset.

    Args:
        variant: ``"white"``, ``"dark"``, or ``"icon"``.

    Returns:
        RGBA ``Image`` or ``None`` if the file is missing.
    """
    brand = get_brand()
    key_map = {
        "white": "logo_path",
        "dark": "logo_dark_path",
        "icon": "logo_icon_path",
    }
    rel = brand.get(key_map.get(variant, "logo_path"), "assets/logo_white.png")
    path = get_project_root() / rel
    if path.exists():
        return Image.open(path).convert("RGBA")
    return None
