"""Cover generator – creates KDP-compliant cover PNG and PDF."""

import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter

from ..utils.helpers import load_palettes, get_project_root, ensure_dir
from .typography import Typography


# KDP spine width constants (inches per page)
_SPINE_WHITE = 0.002252
_SPINE_CREAM = 0.0025
_SPINE_MIN = 0.0625
_BLEED = 0.125  # inches


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    hex_color = hex_color.lstrip("#")
    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)
    return (r, g, b)


class CoverGenerator:
    """Generates print-ready KDP book covers as PNG and PDF."""

    def __init__(
        self,
        photos_dir: Optional[str] = None,
        dpi: int = 300,
    ) -> None:
        self.photos_dir = Path(photos_dir) if photos_dir else None
        self.dpi = dpi
        self._typography = Typography()

        try:
            self._palettes = load_palettes().get("palettes", {})
        except Exception:
            self._palettes = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(
        self,
        title: str,
        subtitle: str,
        author: str,
        niche: str,
        puzzle_type: str,
        page_count: int = 100,
        output_dir: Optional[str] = None,
        palette_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate a full-bleed cover PNG and PDF.

        Returns:
            Dict with keys: cover_png, cover_pdf, dimensions.

        Raises:
            RuntimeError: If image generation fails.
        """
        if output_dir is None:
            output_dir = str(get_project_root() / "output" / "covers")
        ensure_dir(output_dir)

        width_px, height_px, spine_px = self._calculate_dimensions(page_count)
        total_width = width_px * 2 + spine_px  # back + spine + front

        palette = self._get_palette(palette_name or niche)
        img = self._create_cover_image(total_width, height_px, palette)

        img = self._add_typography(img, title, subtitle, author, spine_px, width_px, height_px)

        # Draw spine text
        self._add_spine_text(img, title, author, spine_px, height_px)

        # Save files
        safe_title = re.sub(r"[^\w]", "_", title.lower())[:40]
        png_path = str(Path(output_dir) / f"{safe_title}_cover.png")
        pdf_path = str(Path(output_dir) / f"{safe_title}_cover.pdf")

        img.save(png_path, "PNG", dpi=(self.dpi, self.dpi))
        img.save(pdf_path, "PDF", resolution=self.dpi)

        dimensions = {
            "total_width_px": total_width,
            "height_px": height_px,
            "spine_px": spine_px,
            "front_width_px": width_px,
            "back_width_px": width_px,
            "dpi": self.dpi,
        }

        return {
            "cover_png": png_path,
            "cover_pdf": pdf_path,
            "dimensions": dimensions,
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _calculate_dimensions(
        self, page_count: int, paper_type: str = "white"
    ) -> Tuple[int, int, int]:
        """Return (page_width_px, page_height_px, spine_px) for a 8.5x11 book."""
        per_page = _SPINE_WHITE if paper_type == "white" else _SPINE_CREAM
        spine_inches = max(_SPINE_MIN, page_count * per_page)
        # 8.5x11 plus bleed on all sides
        page_w_in = 8.5 + 2 * _BLEED
        page_h_in = 11.0 + 2 * _BLEED
        page_width_px = int(page_w_in * self.dpi)
        page_height_px = int(page_h_in * self.dpi)
        spine_px = int(spine_inches * self.dpi)
        return (page_width_px, page_height_px, spine_px)

    def _get_palette(self, palette_name: str) -> Dict[str, Any]:
        """Return palette dict, falling back to 'calm'."""
        return self._palettes.get(palette_name, self._palettes.get("calm", {
            "primary": "#6B7FA8",
            "secondary": "#3D4E6B",
            "accent": "#A8B4C8",
            "text_color": "#FFFFFF",
            "overlay_color": "#6B7FA8",
            "overlay_opacity": 0.6,
        }))

    def _create_cover_image(
        self, width: int, height: int, palette: Dict[str, Any]
    ) -> Image.Image:
        """Create a gradient cover image with the given palette."""
        img = Image.new("RGB", (width, height))
        primary = _hex_to_rgb(palette.get("primary", "#6B7FA8"))
        secondary = _hex_to_rgb(palette.get("secondary", "#3D4E6B"))
        accent = _hex_to_rgb(palette.get("accent", "#A8B4C8"))

        draw = ImageDraw.Draw(img)

        # Top-to-bottom gradient from secondary to primary
        for y in range(height):
            ratio = y / height
            r = int(secondary[0] + (primary[0] - secondary[0]) * ratio)
            g = int(secondary[1] + (primary[1] - secondary[1]) * ratio)
            b = int(secondary[2] + (primary[2] - secondary[2]) * ratio)
            draw.line([(0, y), (width, y)], fill=(r, g, b))

        # Decorative accent band across the lower third
        band_y = int(height * 0.7)
        band_h = int(height * 0.05)
        for y in range(band_y, band_y + band_h):
            opacity = 1.0 - abs((y - band_y) / band_h - 0.5) * 2
            ar = int(accent[0] * opacity + primary[0] * (1 - opacity))
            ag = int(accent[1] * opacity + primary[1] * (1 - opacity))
            ab_ = int(accent[2] * opacity + primary[2] * (1 - opacity))
            draw.line([(0, y), (width, y)], fill=(ar, ag, ab_))

        # Subtle corner vignette
        img = self._apply_vignette(img, secondary)

        return img

    def _apply_vignette(
        self, img: Image.Image, dark_color: Tuple[int, int, int]
    ) -> Image.Image:
        """Apply a subtle vignette (darkened edges) to the image."""
        vignette = Image.new("RGBA", img.size, (0, 0, 0, 0))
        vdraw = ImageDraw.Draw(vignette)
        steps = 60
        for i in range(steps):
            alpha = int(120 * (i / steps) ** 2)
            vdraw.rectangle(
                [i * 2, i * 2, img.width - i * 2, img.height - i * 2],
                outline=(dark_color[0], dark_color[1], dark_color[2], alpha),
            )
        base = img.convert("RGBA")
        combined = Image.alpha_composite(base, vignette)
        return combined.convert("RGB")

    def _add_typography(
        self,
        img: Image.Image,
        title: str,
        subtitle: str,
        author: str,
        spine_px: int,
        page_w: int,
        height: int,
    ) -> Image.Image:
        """Add title, subtitle, and author text to the front cover panel."""
        draw = ImageDraw.Draw(img)
        text_color = (255, 255, 255)
        shadow_color = (0, 0, 0)

        # Front cover starts after back cover + spine
        front_x = page_w + spine_px
        margin = int(page_w * 0.08)
        text_width = page_w - 2 * margin

        # Title (upper 40% of front cover)
        title_y = int(height * 0.12)
        title_size = max(48, int(page_w * 0.08))
        # Draw shadow for readability
        self._draw_shadow(draw, title, front_x + margin, title_y, text_width, title_size, shadow_color)
        next_y = self._typography.draw_title(
            draw, title, front_x + margin, title_y, text_width, title_size, text_color
        )

        # Subtitle
        sub_y = next_y + int(height * 0.03)
        sub_size = max(28, int(page_w * 0.045))
        next_y = self._typography.draw_subtitle(
            draw, subtitle, front_x + margin, sub_y, text_width, sub_size, text_color
        )

        # Author name near the bottom
        author_y = int(height * 0.82)
        auth_size = max(22, int(page_w * 0.035))
        self._typography.draw_author(
            draw, author, front_x + margin, author_y, text_width, auth_size, text_color
        )

        return img

    def _draw_shadow(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        width: int,
        font_size: int,
        shadow_color: Tuple[int, int, int],
    ) -> None:
        """Draw a semi-transparent text shadow offset by 2px."""
        offset = max(2, font_size // 30)
        shadow_rgba = shadow_color + (140,)
        shadow_img = Image.new("RGBA", draw._image.size, (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(shadow_img)
        font = self._typography.get_font("bold", font_size)
        lines = self._typography.wrap_text(text, font, width, sdraw)
        cy = y
        for line in lines:
            bbox = sdraw.textbbox((0, 0), line, font=font)
            lw = bbox[2] - bbox[0]
            lh = bbox[3] - bbox[1]
            sdraw.text(
                (x + (width - lw) // 2 + offset, cy + offset),
                line,
                font=font,
                fill=shadow_rgba,
            )
            cy += lh + int(font_size * 0.15)
        blurred = shadow_img.filter(ImageFilter.GaussianBlur(radius=2))
        base = draw._image.convert("RGBA")
        combined = Image.alpha_composite(base, blurred)
        draw._image.paste(combined.convert("RGB"))

    def _add_spine_text(
        self,
        img: Image.Image,
        title: str,
        author: str,
        spine_px: int,
        height: int,
    ) -> None:
        """Add rotated title and author text to the spine area."""
        if spine_px < 60:
            return

        back_w = (img.width - spine_px) // 2
        spine_img = Image.new("RGBA", (spine_px, height), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(spine_img)

        font_size = min(spine_px - 8, 24)
        font = self._typography.get_font("bold", font_size)
        text = f"{title}  •  {author}"
        bbox = sdraw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        tx = max(0, (spine_px - tw) // 2)
        ty = int(height * 0.1)
        sdraw.text((tx, ty), text, font=font, fill=(255, 255, 255, 220))

        rotated = spine_img.rotate(90, expand=False)
        base = img.convert("RGBA")
        base.paste(rotated, (back_w, 0), rotated)
        img.paste(base.convert("RGB"))
