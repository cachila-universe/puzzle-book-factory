"""Typography utilities for cover generation."""

import os
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont


class Typography:
    """Handles font loading and text rendering for book covers."""

    def __init__(self, fonts_dir: Optional[str] = None) -> None:
        self.fonts_dir = Path(fonts_dir) if fonts_dir else None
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
        font = self.get_font("regular", font_size)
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
        font = self.get_font("italic", font_size)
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
        """Attempt to load a TTF font file; fall back to default."""
        if self.fonts_dir and self.fonts_dir.exists():
            style_map = {
                "bold": ["Bold.ttf", "bold.ttf", "-Bold.ttf"],
                "italic": ["Italic.ttf", "italic.ttf", "-Italic.ttf"],
                "regular": ["Regular.ttf", "regular.ttf", ".ttf"],
            }
            suffixes = style_map.get(style, ["Regular.ttf"])
            for f in self.fonts_dir.iterdir():
                for suffix in suffixes:
                    if f.name.endswith(suffix):
                        try:
                            return ImageFont.truetype(str(f), size)
                        except Exception:
                            pass

        # Try common system fonts
        system_fonts = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "C:/Windows/Fonts/arial.ttf",
        ]
        for font_path in system_fonts:
            if os.path.exists(font_path):
                try:
                    return ImageFont.truetype(font_path, size)
                except Exception:
                    pass

        # Absolute last resort
        try:
            return ImageFont.load_default()
        except Exception:
            return ImageFont.load_default()
