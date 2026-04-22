"""Typography utilities for cover generation."""

import os
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont


# Paths relative to assets/fonts/ for each logical style.
# Uses Oswald for bold/heading (cover titles), Lato for body and italic.
_FONT_FILES = {
    "regular": "Lato/Lato-Regular.ttf",
    "bold":    "Oswald/static/Oswald-Bold.ttf",
    "italic":  "Lato/Lato-Italic.ttf",
}

# Resolved default: <project_root>/assets/fonts/
_DEFAULT_FONTS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"


class Typography:
    """Handles font loading and text rendering for book covers."""

    def __init__(self, fonts_dir: Optional[str] = None) -> None:
        self.fonts_dir = Path(fonts_dir) if fonts_dir else _DEFAULT_FONTS_DIR
        self._font_cache: dict = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_font(self, style: str = "regular", size: int = 36) -> ImageFont.ImageFont:
        """Return an ImageFont for the given style and size.

        Falls back to Pillow's default font when no font file is available.
        """
        cache_key = (style, size)
        if cache_key in self._font_cache:
            return self._font_cache[cache_key]

        font = self._load_font(style, size)
        self._font_cache[cache_key] = font
        return font

    def draw_title(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        width: int,
        font_size: int = 72,
        color: Tuple[int, int, int] = (255, 255, 255),
    ) -> int:
        """Draw a centred, auto-wrapped title. Returns the y-position after the text."""
        font = self.get_font("bold", font_size)
        lines = self.wrap_text(text, font, width, draw)
        current_y = y
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            line_w = bbox[2] - bbox[0]
            line_h = bbox[3] - bbox[1]
            draw.text(
                (x + (width - line_w) // 2, current_y),
                line,
                font=font,
                fill=color,
            )
            current_y += line_h + int(font_size * 0.15)
        return current_y

    def draw_subtitle(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        width: int,
        font_size: int = 36,
        color: Tuple[int, int, int] = (255, 255, 255),
    ) -> int:
        """Draw a centred subtitle. Returns the y-position after the text."""
        font = self.get_font("bold", font_size)
        lines = self.wrap_text(text, font, width, draw)
        current_y = y
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            line_w = bbox[2] - bbox[0]
            line_h = bbox[3] - bbox[1]
            draw.text(
                (x + (width - line_w) // 2, current_y),
                line,
                font=font,
                fill=color,
            )
            current_y += line_h + int(font_size * 0.15)
        return current_y

    def draw_author(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        width: int,
        font_size: int = 28,
        color: Tuple[int, int, int] = (255, 255, 255),
    ) -> int:
        """Draw a centred author name. Returns the y-position after the text."""
        font = self.get_font("bold", font_size)
        bbox = draw.textbbox((0, 0), text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        draw.text(
            (x + (width - text_w) // 2, y),
            text,
            font=font,
            fill=color,
        )
        return y + text_h + int(font_size * 0.15)

    def get_contrast_color(
        self, bg_color: Tuple[int, int, int]
    ) -> Tuple[int, int, int]:
        """Return black or white based on relative luminance of bg_color."""
        r, g, b = bg_color[:3]
        luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        return (0, 0, 0) if luminance > 0.5 else (255, 255, 255)

    def wrap_text(
        self,
        text: str,
        font: ImageFont.ImageFont,
        max_width: int,
        draw: ImageDraw.ImageDraw,
    ) -> List[str]:
        """Break text into lines that fit within max_width pixels."""
        words = text.split()
        lines: List[str] = []
        current_line = ""

        for word in words:
            test = f"{current_line} {word}".strip()
            bbox = draw.textbbox((0, 0), test, font=font)
            w = bbox[2] - bbox[0]
            if w <= max_width:
                current_line = test
            else:
                if current_line:
                    lines.append(current_line)
                current_line = word

        if current_line:
            lines.append(current_line)

        return lines or [text]

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _load_font(self, style: str, size: int) -> ImageFont.ImageFont:
        """Load the TTF for the given style from assets/fonts/; fall back gracefully."""
        # 1. Try the explicit per-style mapping against the project fonts directory.
        if self.fonts_dir and self.fonts_dir.exists():
            relative = _FONT_FILES.get(style, _FONT_FILES["regular"])
            candidate = self.fonts_dir / relative
            if candidate.exists():
                try:
                    return ImageFont.truetype(str(candidate), size)
                except Exception:
                    pass

            # 2. Fallback: scan all .ttf files recursively and match by suffix.
            suffix_map = {
                "bold":    "-Bold.ttf",
                "italic":  "-Italic.ttf",
                "regular": "-Regular.ttf",
            }
            target_suffix = suffix_map.get(style, "-Regular.ttf")
            for f in sorted(self.fonts_dir.rglob("*.ttf")):
                if f.name.endswith(target_suffix):
                    try:
                        return ImageFont.truetype(str(f), size)
                    except Exception:
                        pass

        # 3. macOS / Windows system font fallbacks.
        system_fonts = [
            "/System/Library/Fonts/Helvetica.ttc",
            "C:/Windows/Fonts/arial.ttf",
        ]
        for font_path in system_fonts:
            if os.path.exists(font_path):
                try:
                    return ImageFont.truetype(font_path, size)
                except Exception:
                    pass

        return ImageFont.load_default()
