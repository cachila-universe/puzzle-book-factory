"""PDF builder – assembles a complete KDP-compliant puzzle book interior."""

import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.rl_config import defaultPageSize  # noqa: F401 — ensure config loaded
import reportlab.rl_config

# Force ReportLab to embed ALL fonts (no subsetting) for KDP compliance
reportlab.rl_config.autoGenerateMissingTTFName = True

from ..covers.identity import hex_to_rgb_float, get_brand

# KDP margin constants (inches)
_GUTTER = 0.75
_OUTSIDE = 0.625
_TOP = 0.75
_BOTTOM = 0.75
_INNER_PAD = 10  # inner padding (pts) from content box edges for text/puzzle balance

# ── Interior visual themes per puzzle type ────────────────────────────
# Each theme defines: header_style, border_style, divider_motif, title_font
_INTERIOR_THEMES: Dict[str, Dict[str, Any]] = {
    "word_search": {
        "header_style": "underline",      # simple gold underline
        "border_style": "none",
        "divider_motif": "dots",          # ··· between sections
        "title_font": "Oswald-Bold",
    },
    "sudoku": {
        "header_style": "box",            # number in a coloured box
        "border_style": "corner_marks",   # L-shaped corner marks
        "divider_motif": "line",
        "title_font": "Merriweather-Bold",
    },
    "window_sudoku": {
        "header_style": "box",
        "border_style": "corner_marks",
        "divider_motif": "line",
        "title_font": "Merriweather-Bold",
    },
    "star_sudoku": {
        "header_style": "box",
        "border_style": "corner_marks",
        "divider_motif": "line",
        "title_font": "Merriweather-Bold",
    },
    "samurai_sudoku": {
        "header_style": "box",
        "border_style": "corner_marks",
        "divider_motif": "line",
        "title_font": "Merriweather-Bold",
    },
    "crossword": {
        "header_style": "banner",         # full-width coloured banner
        "border_style": "thin_frame",     # thin border around content
        "divider_motif": "diamond",
        "title_font": "Oswald-Bold",
    },
    "maze": {
        "header_style": "underline",
        "border_style": "dashed",         # dashed border
        "divider_motif": "arrow",         # → arrow motif
        "title_font": "Oswald-Bold",
    },
    "combo": {
        "header_style": "underline",
        "border_style": "none",
        "divider_motif": "dots",
        "title_font": "Oswald-Bold",
    },
}

# Font paths (relative to project root)
_FONTS_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"

_FONT_MAP = {
    # (family, reportlab_name, relative_path_from_fonts_dir)
    "Lato":             _FONTS_DIR / "Lato" / "Lato-Regular.ttf",
    "Lato-Bold":        _FONTS_DIR / "Lato" / "Lato-Bold.ttf",
    "Lato-Italic":      _FONTS_DIR / "Lato" / "Lato-Italic.ttf",
    "Lato-BoldItalic":  _FONTS_DIR / "Lato" / "Lato-BoldItalic.ttf",
    "Oswald-Bold":      _FONTS_DIR / "Oswald" / "static" / "Oswald-Bold.ttf",
    "Merriweather":     _FONTS_DIR / "Merriweather" / "static" / "Merriweather_24pt-Regular.ttf",
    "Merriweather-Bold": _FONTS_DIR / "Merriweather" / "static" / "Merriweather_24pt-Bold.ttf",
}

_fonts_registered = False


def _register_fonts():
    """Register custom TTF fonts with ReportLab (once)."""
    global _fonts_registered
    if _fonts_registered:
        return
    for name, path in _FONT_MAP.items():
        if path.exists():
            try:
                pdfmetrics.registerFont(TTFont(name, str(path)))
            except Exception:
                pass
    _fonts_registered = True


# Fallback-safe font getters: if custom font isn't registered, fall back to Helvetica family
def _f(name: str) -> str:
    """Return font name if registered, else Helvetica equivalent."""
    try:
        pdfmetrics.getFont(name)
        return name
    except Exception:
        mapping = {
            "Lato": "Helvetica",
            "Lato-Bold": "Helvetica-Bold",
            "Lato-Italic": "Helvetica-Oblique",
            "Lato-BoldItalic": "Helvetica-BoldOblique",
            "Oswald-Bold": "Helvetica-Bold",
            "Merriweather": "Times-Roman",
            "Merriweather-Bold": "Times-Bold",
        }
        return mapping.get(name, "Helvetica")


# ── Niche icon mapping ──────────────────────────────────────────────
# Maps niche names to small geometric icon shapes drawn in page headers
_NICHE_ICON_MAP: Dict[str, str] = {
    # Professions
    "nurses": "plus", "doctors": "plus", "veterinarians": "plus",
    "firefighters": "star", "teachers": "diamond", "truck_drivers": "triangle",
    "chefs": "circle", "librarians": "diamond", "mechanics": "triangle",
    "pilots": "triangle",
    # Hobbies – Nature / Outdoor
    "gardening": "diamond", "fishing": "diamond", "camping": "triangle",
    "hiking": "triangle", "birdwatching": "diamond",
    # Hobbies – Indoor / Creative
    "cooking": "circle", "baking": "circle",
    "knitting": "diamond", "crocheting": "diamond", "quilting": "diamond",
    "scrapbooking": "diamond", "photography": "star", "painting": "star",
    "woodworking": "triangle",
    # Demographics
    "seniors": "heart", "large_print_adults": "heart", "retirees": "heart",
    "new_moms": "heart", "kids_6_to_8": "star", "kids_8_to_10": "star",
    "kids_10_to_12": "star", "teens": "star",
    # Interests – Animals
    "dog_lovers": "heart", "cat_lovers": "heart", "horse_lovers": "heart",
    # Interests – Food / Drink
    "coffee_lovers": "circle", "wine_lovers": "circle",
    # Interests – Travel / Outdoors
    "travel": "triangle", "ocean_lovers": "diamond", "mountain_lovers": "triangle",
    "beach_lovers": "diamond",
    # Interests – Creative / Wellness
    "music_lovers": "star", "yoga": "heart", "meditation": "heart",
    "sports_fans": "star", "astronomy": "star",
    # Seasonal
    "christmas": "star", "halloween": "star", "valentines_day": "heart",
    "summer": "diamond", "spring": "diamond", "thanksgiving": "star",
    "easter": "star",
    # Travel
    "rv_travelers": "triangle", "road_trip": "triangle",
    "cruise_lovers": "diamond", "backpackers": "triangle",
    "camping_road_trip": "triangle",
}


_INSTRUCTIONS = {
    "word_search": (
        "HOW TO PLAY\n\n"
        "Find the hidden words listed below each puzzle. Words may be hidden "
        "horizontally, vertically, or diagonally – and may run forwards or backwards. "
        "Circle or highlight each word when you find it. "
        "Solutions are provided at the back of the book."
    ),
    "sudoku": (
        "HOW TO PLAY\n\n"
        "Fill the 9×9 grid so that every row, every column, and every 3×3 box "
        "contains each of the digits 1 through 9 exactly once. "
        "Use logic to determine the correct placement for each number. "
        "Solutions are provided at the back of the book."
    ),
    "window_sudoku": (
        "HOW TO PLAY — WINDOW SUDOKU\n\n"
        "Follow standard Sudoku rules: every row, column, and 3×3 box must "
        "contain 1–9. Additionally, each of the four shaded 'window' regions "
        "(marked in grey) must also contain each digit 1–9 exactly once. "
        "Solutions are provided at the back of the book."
    ),
    "star_sudoku": (
        "HOW TO PLAY — STAR SUDOKU\n\n"
        "Fill the 6×6 grid so that every row, column, and irregularly-shaped "
        "region (outlined in bold) contains the digits 1–6 exactly once. "
        "A fun, quicker Sudoku variant! Solutions at the back."
    ),
    "samurai_sudoku": (
        "HOW TO PLAY — SAMURAI SUDOKU\n\n"
        "Five standard 9×9 Sudoku grids overlap in a cross pattern. "
        "Each grid follows normal Sudoku rules. Where grids overlap, "
        "the shared cells must satisfy BOTH grids simultaneously. "
        "Solutions are provided at the back of the book."
    ),
    "maze": (
        "HOW TO PLAY\n\n"
        "Find your way from the entrance (▶) to the exit (★). "
        "Navigate through the passages without crossing any walls. "
        "Solutions are provided at the back of the book."
    ),
    "crossword": (
        "HOW TO PLAY\n\n"
        "Fill in the white squares with letters to form words. "
        "Use the numbered clues – Across and Down – to determine each answer. "
        "Black squares separate the words. "
        "Solutions are provided at the back of the book."
    ),
}


class PDFBuilder:
    """Builds a complete KDP interior PDF for any supported puzzle type."""

    # Dedication page templates keyed by niche (fallback: generic)
    _DEDICATION_TEMPLATES: Dict[str, str] = {
        "nurses": "This book is dedicated to every nurse who gives so much of themselves\nto care for others. You deserve a moment of peace and fun.",
        "teachers": "For the teachers who shape minds and inspire futures.\nTake a well-earned break — you've earned it.",
        "firefighters": "To the brave men and women who run toward danger\nso the rest of us can feel safe. This one's for you.",
        "seniors": "For those with a lifetime of wisdom and the good sense\nto keep their minds sharp. Enjoy every puzzle!",
        "dog_lovers": "For everyone who knows that life is better\nwith a dog by your side.",
        "cat_lovers": "For the cat people — the ones who know\nthe best things in life purr.",
        "gardening": "For those who find peace with their hands in the soil\nand joy in watching things grow.",
        "fishing": "For the patient ones who know that the best moments\nhappen between the casts.",
        "camping": "For the adventurers who feel most at home\nunder an open sky.",
        "cooking": "For every home chef who knows that the secret ingredient\nis always love.",
        "travel": "For the wanderers, the explorers, and everyone\nwho believes the journey is the destination.",
        "coffee_lovers": "For those who know that every great day\nstarts with a great cup of coffee.",
        "astronomy": "For the stargazers and dreamers\nwho never stop looking up.",
        # Additional hobbies
        "hiking": "For those who find clarity on the trail\nand peace at the summit.",
        "birdwatching": "For the patient observers who find wonder\nin every feather and every song.",
        "baking": "For those who measure love in cups and tablespoons\nand share it fresh from the oven.",
        "knitting": "For the crafters whose needles click in rhythm\nwith their thoughts — stitch by peaceful stitch.",
        "crocheting": "For the makers who turn a single hook and yarn\ninto something beautiful.",
        "photography": "For those who see the world in frames\nand capture beauty others walk right past.",
        "painting": "For the artists who see color everywhere\nand bring blank canvases to life.",
        "woodworking": "For those who shape raw wood with patient hands\nand find beauty in the grain.",
        "quilting": "For the quilters who piece together fabric and memories\none square at a time.",
        "scrapbooking": "For those who know that every photo, every ticket stub,\nevery little keepsake tells a story worth saving.",
        # Additional professions
        "truck_drivers": "For the men and women who keep the world moving\nmile after steady mile.",
        "doctors": "For the healers who carry the weight of others' health\nand still find time to care. You deserve this break.",
        "veterinarians": "For those who speak for the ones who can't\nand heal them with gentle hands.",
        "chefs": "For every chef who turns ingredients into art\nand nourishes both body and soul.",
        "librarians": "For the keepers of stories and knowledge\nwho help us all find what we're looking for.",
        "mechanics": "For the ones who listen to engines the way\nothers listen to music — and fix what the rest of us can't.",
        "pilots": "For those who see the world from above\nand still find wonder in the view.",
        # Demographics
        "large_print_adults": "For those who enjoy a good puzzle\nin a size that's easy on the eyes.",
        "kids_6_to_8": "For the young puzzlers who are just getting started\non their greatest adventure — learning!",
        "kids_8_to_10": "For the curious minds who love a good challenge\nand always want to figure things out.",
        "kids_10_to_12": "For the sharp young thinkers\nwho are ready for puzzles that make them proud.",
        "teens": "For the teens who'd rather solve puzzles\nthan scroll — you're cooler than you think.",
        "retirees": "For those enjoying the freedom they've earned\none puzzle at a time. You've got all the time in the world.",
        "new_moms": "For the new moms who deserve a quiet moment\nand a little brain exercise between the feedings.",
        # Interests
        "horse_lovers": "For those whose hearts beat faster\nat the sound of hooves on open ground.",
        "wine_lovers": "For those who know that the best things in life\nare meant to be savored slowly.",
        "ocean_lovers": "For those who feel most alive\nwith salt in the air and sand between their toes.",
        "mountain_lovers": "For those who find peace in the peaks\nand strength in the climb.",
        "beach_lovers": "For the sun chasers and wave watchers\nwho know the shore is where the heart is.",
        "music_lovers": "For those whose lives have a soundtrack\nand whose hearts beat to the rhythm.",
        "yoga": "For those who find strength in stillness\nand peace in every breath.",
        "meditation": "For those who know that the greatest journey\nis the one within.",
        "sports_fans": "For the fans who live and breathe the game\nand never miss a moment of the action.",
        # Seasonal
        "christmas": "For those who love the magic of the season\nand the joy of giving — even to themselves.",
        "halloween": "For the spooky souls who love a good mystery\nand a puzzle that goes bump in the night.",
        "valentines_day": "For the ones you love — and for the love\nof a good puzzle.",
        "summer": "For the long, lazy days\nwhen a puzzle is the perfect companion.",
        "spring": "For those who welcome new beginnings\nand fresh challenges with open arms.",
        "thanksgiving": "For those who are thankful\nfor family, good food, and a great puzzle.",
        "easter": "For the egg hunters and springtime celebrators\nwho love a playful challenge.",
        # Travel
        "rv_travelers": "For the road warriors who call\nevery campground home.",
        "road_trip": "For those who know that the best adventures\nhappen between Point A and Point B.",
        "cruise_lovers": "For those who love the open sea\nand a good puzzle on the deck.",
        "backpackers": "For the ones who carry everything they need\non their backs — and a puzzle in their pocket.",
        "camping_road_trip": "For the adventurers who combine the open road\nwith the great outdoors.",
    }
    _DEDICATION_GENERIC = (
        "This book is for you — the puzzle lover who knows\n"
        "that the best way to unwind is one clue at a time.\n"
        "Enjoy every page."
    )

    def __init__(
        self,
        output_path: str,
        title: str = "Puzzle Book",
        author: str = "Author",
        trim_size: Tuple[float, float] = (8.5, 11.0),
        large_print: bool = False,
        tier_color: Optional[str] = None,
        sibling_books: Optional[List[Dict[str, str]]] = None,
        puzzle_type: str = "word_search",
        niche: str = "",
    ) -> None:
        _register_fonts()
        self.output_path = output_path
        self.title = title
        self.author = author
        self.trim_size = trim_size
        self.large_print = large_print
        self._page_w = trim_size[0] * inch
        self._page_h = trim_size[1] * inch
        self._total_pages = 0
        self._sibling_books = sibling_books or []
        self._puzzle_idx_offset = 0  # set dynamically before puzzle loop

        # Interior visual theme (varies by puzzle type)
        self._theme = _INTERIOR_THEMES.get(
            puzzle_type, _INTERIOR_THEMES["word_search"]
        )

        # Derive interior colours from tier_color (or fall back to brand defaults)
        brand = get_brand()
        if tier_color:
            self._primary_rgb = hex_to_rgb_float(tier_color)
        else:
            self._primary_rgb = hex_to_rgb_float(brand["navy"])
        self._accent_rgb = hex_to_rgb_float(brand["gold"])

        # Niche interior theming
        self._niche = niche
        self._niche_display = niche.replace("_", " ").title() if niche else ""
        self._niche_icon = _NICHE_ICON_MAP.get(niche, "diamond")

    # ------------------------------------------------------------------
    # Themed drawing helpers
    # ------------------------------------------------------------------

    def _draw_page_background(self, c: rl_canvas.Canvas, layout: Dict[str, float]) -> None:
        """Draw a subtle tinted background and decorative elements on puzzle pages."""
        w = self._page_w
        h = self._page_h

        # Very faint tier-colour wash — clipped to content area to stay within KDP margins
        pr, pg, pb = self._primary_rgb
        c.setFillColorRGB(
            0.98 + pr * 0.02,
            0.98 + pg * 0.02,
            0.97 + pb * 0.02,
        )
        c.rect(layout["content_x"], layout["content_y"],
               layout["content_w"], layout["content_h"], fill=1, stroke=0)

        # Decorative top accent line (thin, tier-coloured) — inside content area
        c.setStrokeColorRGB(*self._primary_rgb, alpha=0.15)
        c.setLineWidth(0.5)
        c.line(layout["content_x"], h - layout["top"],
               layout["content_x"] + layout["content_w"], h - layout["top"])

        # Decorative bottom accent line — inside content area
        c.setStrokeColorRGB(*self._accent_rgb, alpha=0.20)
        c.setLineWidth(0.5)
        c.line(layout["content_x"], layout["content_y"],
               layout["content_x"] + layout["content_w"], layout["content_y"])

    def _draw_themed_header(
        self, c: rl_canvas.Canvas, text: str, layout: Dict[str, float],
    ) -> float:
        """Draw a puzzle header using the active theme style. Returns line_y."""
        # The two decorative lines define the header band:
        #   top_line_y  = h - layout["top"] + 4  (drawn in _draw_page_background)
        #   bottom_line (line_y) drawn below
        # Text must be vertically centred between them.
        top_line_y = self._page_h - layout["top"]
        line_y = self._page_h - layout["top"] - 26  # bottom accent line
        # Centre text baseline between the two lines (accounting for font ascent)
        font_size = 13
        band_mid = (top_line_y + line_y) / 2
        header_y = band_mid - font_size * 0.35

        style = self._theme["header_style"]
        title_font = _f(self._theme["title_font"])

        if style == "banner":
            banner_h = 24
            c.setFillColorRGB(*self._primary_rgb)
            c.rect(
                layout["content_x"], line_y,
                layout["content_w"], top_line_y - line_y,
                fill=1, stroke=0,
            )
            c.setFillColorRGB(1, 1, 1)
            c.setFont(title_font, font_size)
            c.drawString(layout["content_x"] + 6, header_y, text)
        elif style == "box":
            box_h = 18
            box_y = header_y - 3
            c.setFillColorRGB(*self._primary_rgb)
            c.roundRect(
                layout["content_x"], box_y, 28, box_h, 4,
                fill=1, stroke=0,
            )
            parts = text.split()
            num = parts[-1] if parts else ""
            c.setFillColorRGB(1, 1, 1)
            c.setFont(_f("Lato-Bold"), 12)
            c.drawCentredString(layout["content_x"] + 12, header_y, num)
            c.setFillColorRGB(*self._primary_rgb)
            c.setFont(title_font, font_size)
            label = " ".join(parts[:-1]) if len(parts) > 1 else text
            c.drawString(layout["content_x"] + 34, header_y, label)
        else:
            c.setFont(title_font, font_size)
            c.setFillColorRGB(*self._primary_rgb)
            c.drawString(layout["content_x"], header_y, text)

        # Decorative line
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(1.0)
        c.line(layout["content_x"], line_y, layout["content_x"] + layout["content_w"], line_y)

        return line_y

    def _draw_themed_border(self, c: rl_canvas.Canvas, layout: Dict[str, float]) -> None:
        """Draw page border based on theme style."""
        style = self._theme["border_style"]
        x = layout["content_x"]
        y = layout["content_y"]
        w = layout["content_w"]
        h = layout["content_h"]

        if style == "corner_marks":
            mark = 18
            c.setStrokeColorRGB(*self._primary_rgb)
            c.setLineWidth(1.2)
            # Top-left
            c.line(x, y + h, x + mark, y + h)
            c.line(x, y + h, x, y + h - mark)
            # Top-right
            c.line(x + w, y + h, x + w - mark, y + h)
            c.line(x + w, y + h, x + w, y + h - mark)
            # Bottom-left
            c.line(x, y, x + mark, y)
            c.line(x, y, x, y + mark)
            # Bottom-right
            c.line(x + w, y, x + w - mark, y)
            c.line(x + w, y, x + w, y + mark)
        elif style == "thin_frame":
            c.setStrokeColorRGB(0.75, 0.75, 0.75)
            c.setLineWidth(0.5)
            c.rect(x, y, w, h, fill=0, stroke=1)
        elif style == "dashed":
            c.setStrokeColorRGB(0.6, 0.6, 0.6)
            c.setLineWidth(0.5)
            c.setDash(4, 3)
            c.rect(x, y, w, h, fill=0, stroke=1)
            c.setDash()  # reset

    def _draw_niche_icon(
        self, c: rl_canvas.Canvas,
        x: float, y: float, size: float,
        color: Tuple[float, float, float],
    ) -> None:
        """Draw a small decorative icon for the current niche category."""
        icon = self._niche_icon
        c.saveState()
        c.setFillColorRGB(*color)
        s = size

        if icon == "plus":
            # Medical cross
            t = s * 0.3
            c.rect(x - t / 2, y - s / 2, t, s, fill=1, stroke=0)
            c.rect(x - s / 2, y - t / 2, s, t, fill=1, stroke=0)
        elif icon == "star":
            # 5-point star
            p = c.beginPath()
            for i in range(5):
                angle = math.radians(90 + i * 72)
                ox_ = x + s / 2 * math.cos(angle)
                oy_ = y + s / 2 * math.sin(angle)
                inner_angle = math.radians(90 + i * 72 + 36)
                ix_ = x + s / 5 * math.cos(inner_angle)
                iy_ = y + s / 5 * math.sin(inner_angle)
                if i == 0:
                    p.moveTo(ox_, oy_)
                else:
                    p.lineTo(ox_, oy_)
                p.lineTo(ix_, iy_)
            p.close()
            c.drawPath(p, fill=1, stroke=0)
        elif icon == "heart":
            # Heart shape: two circles + triangle
            r = s * 0.25
            c.circle(x - r, y + r * 0.5, r, fill=1, stroke=0)
            c.circle(x + r, y + r * 0.5, r, fill=1, stroke=0)
            p = c.beginPath()
            p.moveTo(x - s * 0.45, y + r * 0.2)
            p.lineTo(x, y - s * 0.45)
            p.lineTo(x + s * 0.45, y + r * 0.2)
            p.close()
            c.drawPath(p, fill=1, stroke=0)
        elif icon == "triangle":
            # Upward triangle
            p = c.beginPath()
            p.moveTo(x, y + s / 2)
            p.lineTo(x - s / 2, y - s / 3)
            p.lineTo(x + s / 2, y - s / 3)
            p.close()
            c.drawPath(p, fill=1, stroke=0)
        elif icon == "circle":
            c.circle(x, y, s * 0.4, fill=1, stroke=0)
        else:
            # Default: diamond
            p = c.beginPath()
            p.moveTo(x, y + s / 2)
            p.lineTo(x + s / 2, y)
            p.lineTo(x, y - s / 2)
            p.lineTo(x - s / 2, y)
            p.close()
            c.drawPath(p, fill=1, stroke=0)

        c.restoreState()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build(
        self,
        puzzles: List[Dict],
        puzzle_type: str,
        niche: str,
        metadata: Optional[Dict] = None,
    ) -> str:
        """Build the complete interior PDF.

        Args:
            puzzles: List of puzzle dicts as returned by the generators.
            puzzle_type: One of word_search, sudoku, maze, crossword.
            niche: The niche/theme name.
            metadata: Optional metadata dict with title, subtitle, description.

        Returns:
            Path to the generated PDF file.
        """
        # Set niche from build param if not provided in constructor
        if niche and not self._niche:
            self._niche = niche
            self._niche_display = niche.replace("_", " ").title()
            self._niche_icon = _NICHE_ICON_MAP.get(niche, "diamond")
        meta = metadata or {}
        title = meta.get("title", self.title)
        subtitle = meta.get("subtitle", "")
        description = meta.get("description", "")
        copyright_text = meta.get("copyright_notice", f"© {self.author}. All rights reserved.")

        os.makedirs(os.path.dirname(os.path.abspath(self.output_path)), exist_ok=True)

        c = rl_canvas.Canvas(
            self.output_path,
            pagesize=(self._page_w, self._page_h),
        )
        c.setTitle(title)
        c.setAuthor(self.author)

        page_num = 1

        # Front matter
        self._add_title_page(c, title, subtitle, self.author)
        c.showPage()
        page_num += 1

        self._add_copyright_page(c, copyright_text)
        c.showPage()
        page_num += 1

        self._add_dedication_page(c)
        c.showPage()
        page_num += 1

        self._add_instructions_page(c, puzzle_type)
        c.showPage()
        page_num += 1

        # Table of contents
        puzzle_type_display = puzzle_type.replace("_", " ").title()
        toc_sections = [
            ("Puzzles", page_num + 1),  # +1 for this TOC page itself
        ]
        if len(puzzles) > 0:
            toc_sections.append(("Solutions", page_num + 1 + len(puzzles)))
        self._add_table_of_contents(c, toc_sections)
        c.showPage()
        page_num += 1

        # Puzzle pages
        puzzle_start_page = page_num
        self._puzzle_idx_offset = page_num - 1  # for correct puzzle numbering
        render_fn = {
            "word_search": self._add_word_search_page,
            "sudoku": self._add_sudoku_page,
            "window_sudoku": self._add_sudoku_page,
            "star_sudoku": self._add_sudoku_page,
            "samurai_sudoku": self._add_samurai_sudoku_page,
            "maze": self._add_maze_page,
            "crossword": self._add_crossword_page,
        }.get(puzzle_type, self._add_word_search_page)

        for idx, puzzle in enumerate(puzzles, start=1):
            render_fn(c, puzzle, page_num)
            self._add_page_number(c, page_num, 0)  # total unknown at this stage
            c.showPage()
            page_num += 1

        # Solutions section
        c.bookmarkPage("solutions")
        self._add_solutions_section(c, puzzles, puzzle_type, page_num)

        # Notes pages (adds perceived value and page count)
        for _ in range(4):
            self._add_notes_page(c)

        # Cross-promotion page (other books in the cluster)
        if self._sibling_books:
            self._add_cross_promotion_page(c)

        c.save()
        return self.output_path

    def build_combo(
        self,
        puzzle_groups: List[Tuple[str, List[Dict]]],
        niche: str,
        metadata: Optional[Dict] = None,
    ) -> str:
        """Build a combo/variety book with multiple puzzle types.

        Args:
            puzzle_groups: List of (puzzle_type, puzzles) tuples.
            niche: The niche/theme name.
            metadata: Optional metadata dict.

        Returns:
            Path to the generated PDF file.
        """
        # Set niche from build param if not provided in constructor
        if niche and not self._niche:
            self._niche = niche
            self._niche_display = niche.replace("_", " ").title()
            self._niche_icon = _NICHE_ICON_MAP.get(niche, "diamond")
        meta = metadata or {}
        title = meta.get("title", self.title)
        subtitle = meta.get("subtitle", "")
        copyright_text = meta.get("copyright_notice", f"© {self.author}. All rights reserved.")

        os.makedirs(os.path.dirname(os.path.abspath(self.output_path)), exist_ok=True)

        c = rl_canvas.Canvas(
            self.output_path,
            pagesize=(self._page_w, self._page_h),
        )
        c.setTitle(title)
        c.setAuthor(self.author)

        page_num = 1

        # Front matter
        self._add_title_page(c, title, subtitle, self.author)
        c.showPage()
        page_num += 1

        self._add_copyright_page(c, copyright_text)
        c.showPage()
        page_num += 1

        self._add_dedication_page(c)
        c.showPage()
        page_num += 1

        # Instructions for each puzzle type
        seen_types: set = set()
        for pt, _ in puzzle_groups:
            if pt not in seen_types:
                self._add_instructions_page(c, pt)
                c.showPage()
                page_num += 1
                seen_types.add(pt)

        # Table of contents for combo book
        toc_sections = []
        offset = page_num + 1  # +1 for this TOC page
        for pt, puzzles in puzzle_groups:
            toc_sections.append((pt.replace("_", " ").title(), offset))
            offset += len(puzzles)
        toc_sections.append(("Solutions", offset))
        self._add_table_of_contents(c, toc_sections)
        c.showPage()
        page_num += 1

        # All puzzle sections with type dividers
        all_puzzles: List[Tuple[str, Dict]] = []
        for pt, puzzles in puzzle_groups:
            for p in puzzles:
                all_puzzles.append((pt, p))

        self._puzzle_idx_offset = page_num - 1  # for correct puzzle numbering
        for idx, (pt, puzzle) in enumerate(all_puzzles, start=1):
            render_fn = {
                "word_search": self._add_word_search_page,
                "sudoku": self._add_sudoku_page,
                "window_sudoku": self._add_sudoku_page,
                "star_sudoku": self._add_sudoku_page,
                "samurai_sudoku": self._add_samurai_sudoku_page,
                "maze": self._add_maze_page,
                "crossword": self._add_crossword_page,
            }.get(pt, self._add_word_search_page)

            render_fn(c, puzzle, page_num)
            self._add_page_number(c, page_num, 0)
            c.showPage()
            page_num += 1

        # Solutions for all puzzle groups
        c.bookmarkPage("solutions")
        all_flat: List[Dict] = []
        all_types: List[str] = []
        for pt, puzzles in puzzle_groups:
            all_flat.extend(puzzles)
            all_types.extend([pt] * len(puzzles))

        # Use word_search solution renderer as default; each type renders correctly
        for pt, puzzles in puzzle_groups:
            self._add_solutions_section(c, puzzles, pt, page_num)

        # Notes pages (adds perceived value and page count)
        for _ in range(4):
            self._add_notes_page(c)

        # Cross-promotion page (other books in the cluster)
        if self._sibling_books:
            self._add_cross_promotion_page(c)

        c.save()
        return self.output_path

    # ------------------------------------------------------------------
    # Page builders
    # ------------------------------------------------------------------

    def _setup_page(self) -> Dict[str, float]:
        """Return page layout metrics in points."""
        return {
            "gutter": _GUTTER * inch,
            "outside": _OUTSIDE * inch,
            "top": _TOP * inch,
            "bottom": _BOTTOM * inch,
            "content_w": self._page_w - (_GUTTER + _OUTSIDE) * inch,
            "content_h": self._page_h - (_TOP + _BOTTOM) * inch,
            "content_x": _GUTTER * inch,
            "content_y": _BOTTOM * inch,
        }

    def _add_title_page(
        self,
        c: rl_canvas.Canvas,
        title: str,
        subtitle: str,
        author: str,
    ) -> None:
        layout = self._setup_page()
        cx = self._page_w / 2
        w = self._page_w
        h = self._page_h

        # Elegant background band — constrained to content area for KDP compliance
        c.setFillColorRGB(*self._primary_rgb)
        c.rect(layout["gutter"], h * 0.25, layout["content_w"], h * 0.55, fill=1, stroke=0)

        # Decorative top line — within content margins
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(2.5)
        c.line(layout["gutter"] + 10, h * 0.78, layout["gutter"] + layout["content_w"] - 10, h * 0.78)

        # Title in Oswald Bold
        c.setFillColorRGB(1, 1, 1)
        c.setFont(_f("Oswald-Bold"), 40)
        self._draw_centered_wrapped(c, title, cx, h * 0.68, 40, w - 2 * inch)

        # Decorative divider
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(1.5)
        c.line(w * 0.30, h * 0.52, w * 0.70, h * 0.52)

        # Ornamental diamond
        mid_x = cx
        mid_y = h * 0.52
        c.setFillColorRGB(*self._accent_rgb)
        p = c.beginPath()
        p.moveTo(mid_x, mid_y + 6)
        p.lineTo(mid_x + 6, mid_y)
        p.lineTo(mid_x, mid_y - 6)
        p.lineTo(mid_x - 6, mid_y)
        p.close()
        c.drawPath(p, fill=1, stroke=0)

        # Subtitle in Merriweather
        if subtitle:
            c.setFont(_f("Merriweather"), 16)
            c.setFillColorRGB(0.82, 0.82, 0.82)
            self._draw_centered_wrapped(c, subtitle, cx, h * 0.45, 16, w - 2.5 * inch)

        # Decorative bottom line — within content margins
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(2.5)
        c.line(layout["gutter"] + 10, h * 0.27, layout["gutter"] + layout["content_w"] - 10, h * 0.27)

        # Author name in Lato Italic
        c.setFillColorRGB(0.45, 0.45, 0.45)
        c.setFont(_f("Lato-Italic"), 14)
        c.drawCentredString(cx, h * 0.12, f"by {author}")

    def _add_copyright_page(
        self,
        c: rl_canvas.Canvas,
        copyright_text: str,
    ) -> None:
        layout = self._setup_page()
        x = layout["content_x"]
        max_w = layout["content_w"]
        y = self._page_h - layout["top"] - 20

        bottom_limit = layout["content_y"] + 10

        def _draw_wrapped(text: str, font: str, size: float) -> None:
            nonlocal y
            c.setFont(font, size)
            line_h = size + 4
            for line in text.split("\n"):
                words = line.split()
                current = ""
                for word in words:
                    test = f"{current} {word}".strip()
                    if c.stringWidth(test, font, size) <= max_w:
                        current = test
                    else:
                        if current:
                            if y < bottom_limit:
                                return
                            c.drawString(x, y, current)
                            y -= line_h
                        current = word
                if current:
                    if y < bottom_limit:
                        return
                    c.drawString(x, y, current)
                    y -= line_h

        c.setFont(_f("Lato-Bold"), 11)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(x, y, "Copyright Notice")
        y -= 20

        c.setFillColorRGB(0.1, 0.1, 0.1)
        _draw_wrapped(copyright_text, _f("Lato"), 9)

    def _add_dedication_page(self, c: rl_canvas.Canvas) -> None:
        """Add a warm dedication / intro page."""
        layout = self._setup_page()
        cx = self._page_w / 2
        h = self._page_h

        text = self._DEDICATION_TEMPLATES.get(self._niche, self._DEDICATION_GENERIC)

        # Centre the dedication vertically
        y = h * 0.55

        # Decorative top ornament
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(1)
        c.line(cx - 40, y + 40, cx + 40, y + 40)
        c.setFillColorRGB(*self._accent_rgb)
        # Diamond
        p = c.beginPath()
        p.moveTo(cx, y + 46)
        p.lineTo(cx + 5, y + 40)
        p.lineTo(cx, y + 34)
        p.lineTo(cx - 5, y + 40)
        p.close()
        c.drawPath(p, fill=1, stroke=0)

        # Dedication text — join all hardcoded newlines into a single paragraph so
        # word-wrap is driven purely by content_w (correct for any trim size).
        ded_font = _f("Merriweather")
        ded_size = 13
        c.setFont(ded_font, ded_size)
        c.setFillColorRGB(0.25, 0.25, 0.25)
        max_text_w = layout["content_w"]
        line_h = 22
        # Flatten to one paragraph; split on whitespace; greedy-pack each line
        words = " ".join(text.split()).split()
        segment = ""
        for word in words:
            candidate = f"{segment} {word}".strip()
            if c.stringWidth(candidate, ded_font, ded_size) <= max_text_w:
                segment = candidate
            else:
                if segment:
                    c.drawCentredString(cx, y, segment)
                    y -= line_h
                segment = word
        if segment:
            c.drawCentredString(cx, y, segment)
            y -= line_h

        # Bottom ornament
        y -= 20
        c.setStrokeColorRGB(*self._accent_rgb)
        c.line(cx - 40, y, cx + 40, y)

    def _add_table_of_contents(
        self,
        c: rl_canvas.Canvas,
        sections: list,
    ) -> None:
        """Render a table of contents page.

        Args:
            sections: List of (label, page_number) tuples.
        """
        layout = self._setup_page()
        cx = self._page_w / 2
        y = self._page_h - layout["top"] - 40

        # Title
        c.setFont(_f("Merriweather-Bold"), 22)
        c.setFillColorRGB(*self._primary_rgb)
        c.drawCentredString(cx, y, "Table of Contents")
        y -= 12

        # Decorative underline
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(1.5)
        c.line(cx - 80, y, cx + 80, y)
        y -= 35

        x_left = layout["content_x"] + 10
        x_right = layout["content_x"] + layout["content_w"] - 10

        c.setFillColorRGB(0.15, 0.15, 0.15)
        for label, page in sections:
            c.setFont(_f("Lato"), 12)
            label_w = c.stringWidth(label, _f("Lato"), 12)
            page_str = str(page)
            page_w = c.stringWidth(page_str, _f("Lato"), 12)

            c.drawString(x_left, y, label)
            c.drawRightString(x_right, y, page_str)

            # Dot leader between label and page number
            dot_start = x_left + label_w + 8
            dot_end = x_right - page_w - 8
            if dot_end > dot_start:
                c.setFont(_f("Lato"), 10)
                dot = " . "
                dot_w = c.stringWidth(dot, _f("Lato"), 10)
                dx = dot_start
                while dx + dot_w < dot_end:
                    c.drawString(dx, y, ".")
                    dx += dot_w

            y -= 22
            if y < layout["top"] + 40:
                break

    def _add_instructions_page(
        self, c: rl_canvas.Canvas, puzzle_type: str
    ) -> None:
        layout = self._setup_page()
        instructions = _INSTRUCTIONS.get(puzzle_type, "Solve the puzzles and have fun!")
        cx = self._page_w / 2
        y = self._page_h - layout["top"] - 40

        c.setFont(_f("Merriweather-Bold"), 22)
        c.setFillColorRGB(*self._primary_rgb)
        c.drawCentredString(cx, y, "How to Play")
        y -= 12

        # Decorative underline
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(1.5)
        c.line(cx - 60, y, cx + 60, y)
        y -= 30

        instr_font = _f("Lato")
        instr_size = 12
        c.setFont(instr_font, instr_size)
        c.setFillColorRGB(0.15, 0.15, 0.15)
        instr_bottom = layout["content_y"] + instr_size
        instr_x = layout["content_x"] + 10
        instr_max_w = layout["content_w"] - 20
        for line in instructions.split("\n"):
            if line.startswith("HOW TO PLAY"):
                continue
            if y < instr_bottom:
                break
            if line.strip():
                # Wrap long instruction lines
                words = line.split()
                current = ""
                for word in words:
                    test = f"{current} {word}".strip()
                    if c.stringWidth(test, instr_font, instr_size) <= instr_max_w:
                        current = test
                    else:
                        if current:
                            if y < instr_bottom:
                                break
                            c.drawString(instr_x, y, current)
                            y -= 16
                        current = word
                if current and y >= instr_bottom:
                    c.drawString(instr_x, y, current)
                    y -= 16
            else:
                y -= 8

    def _add_word_search_page(
        self, c: rl_canvas.Canvas, puzzle: Dict, page_num: int
    ) -> None:
        layout = self._setup_page()
        grid = puzzle.get("grid", [])
        words = puzzle.get("words", [])

        if not grid:
            return

        rows = len(grid)
        cols = len(grid[0]) if rows else 0

        # Page background and themed border
        self._draw_page_background(c, layout)
        self._draw_themed_border(c, layout)

        # Themed header
        line_y = self._draw_themed_header(c, f"Puzzle {page_num - self._puzzle_idx_offset}", layout)

        # Inner padding from content box edges
        pad = _INNER_PAD
        inner_x = layout["content_x"] + pad
        inner_w = layout["content_w"] - 2 * pad
        content_w = layout["content_w"]
        avail_top = line_y - 8
        avail_bottom = layout["content_y"] + pad
        avail_h = avail_top - avail_bottom

        # --- Measure grid ---
        max_grid_h = avail_h * 0.60
        cell_size = min(inner_w / cols, max_grid_h / rows)
        grid_w = cell_size * cols
        grid_h = cell_size * rows

        # --- Measure word list ---
        wl_font = _f("Lato")
        wl_size = 9
        wl_header_h = 10 + 6 + 14  # header font + line + gap ≈ 30
        _min_col_gap = 12
        if words:
            max_word_w = max(c.stringWidth(f"\u2022 {w}", wl_font, wl_size) for w in words)
        else:
            max_word_w = 40
        min_col_w = max_word_w + _min_col_gap
        col_count = max(1, min(4, int(inner_w // min_col_w)))
        row_height = wl_size + 4
        words_per_col = math.ceil(len(words) / col_count) if col_count else len(words)
        wl_body_h = words_per_col * row_height
        wl_total_h = wl_header_h + wl_body_h

        # --- Vertical centering ---
        gap_between = 22
        total_content_h = grid_h + gap_between + wl_total_h
        if total_content_h <= avail_h:
            top_offset = (avail_h - total_content_h) / 2
        else:
            top_offset = 0

        grid_top_y = avail_top - top_offset

        # Grid position (centred horizontally)
        start_x = layout["content_x"] + (content_w - grid_w) / 2
        start_y = grid_top_y - grid_h

        # Light grid background
        c.setFillColorRGB(0.97, 0.97, 0.97)
        c.rect(start_x - 4, start_y - 4, grid_w + 8, grid_h + 8, fill=1, stroke=0)

        # Draw letters
        font_size = min(cell_size * 0.65, 12)
        c.setFont(_f("Lato-Bold"), font_size)
        c.setFillColorRGB(0.08, 0.08, 0.08)

        for r, row in enumerate(grid):
            for col_idx, letter in enumerate(row):
                cx = start_x + col_idx * cell_size + cell_size / 2
                cy = start_y + (rows - r - 1) * cell_size + cell_size * 0.25
                c.drawCentredString(cx, cy, letter)

        # Subtle grid lines
        c.setStrokeColorRGB(0.85, 0.85, 0.85)
        c.setLineWidth(0.3)
        for r in range(rows + 1):
            y = start_y + r * cell_size
            c.line(start_x, y, start_x + grid_w, y)
        for col_idx in range(cols + 1):
            x = start_x + col_idx * cell_size
            c.line(x, start_y, x, start_y + grid_h)

        # Grid border
        c.setStrokeColorRGB(0.4, 0.4, 0.4)
        c.setLineWidth(1.0)
        c.rect(start_x, start_y, grid_w, grid_h)

        # -- Word list section (with inner padding) --
        word_y = start_y - gap_between
        c.setFont(_f("Merriweather-Bold"), 10)
        c.setFillColorRGB(*self._primary_rgb)
        c.drawString(inner_x, word_y, "Find These Words:")

        # Thin line
        word_y -= 6
        c.setStrokeColorRGB(0.85, 0.85, 0.85)
        c.setLineWidth(0.5)
        c.line(inner_x, word_y, inner_x + inner_w, word_y)
        word_y -= 14

        c.setFont(wl_font, wl_size)
        c.setFillColorRGB(0.2, 0.2, 0.2)

        col_width = inner_w / col_count
        wl_bottom = avail_bottom

        for i, word in enumerate(words):
            col_idx = i // words_per_col
            row_idx = i % words_per_col
            wx = inner_x + col_idx * col_width
            wy = word_y - row_idx * row_height
            if wy < wl_bottom:
                break
            c.drawString(wx, wy, f"\u2022 {word}")

    def _add_sudoku_page(
        self, c: rl_canvas.Canvas, puzzle: Dict, page_num: int
    ) -> None:
        layout = self._setup_page()
        grid = puzzle.get("puzzle", [])
        difficulty = puzzle.get("difficulty", "medium")

        # Page background and themed border
        self._draw_page_background(c, layout)
        self._draw_themed_border(c, layout)

        # Themed header
        line_y = self._draw_themed_header(c, f"Puzzle {page_num - self._puzzle_idx_offset}", layout)
        # Position difficulty badge centred in header band
        top_line_y = self._page_h - layout["top"]
        badge_mid = (top_line_y + line_y) / 2

        # Difficulty badge
        diff_colors = {"easy": (0.2, 0.65, 0.3), "medium": (0.8, 0.6, 0.1), "hard": (0.8, 0.2, 0.2)}
        dr, dg, db = diff_colors.get(difficulty, (0.5, 0.5, 0.5))
        badge_x = layout["content_x"] + layout["content_w"] - 80
        badge_h = 16
        c.setFillColorRGB(dr, dg, db)
        c.roundRect(badge_x, badge_mid - badge_h / 2, 75, badge_h, 4, fill=1, stroke=0)
        c.setFillColorRGB(1, 1, 1)
        c.setFont(_f("Lato-Bold"), 9)
        c.drawCentredString(badge_x + 37.5, badge_mid - 4, difficulty.upper())

        # Inner padding and vertical centering
        pad = _INNER_PAD
        avail_top = line_y - 8
        avail_bottom = layout["content_y"] + pad
        avail_h = avail_top - avail_bottom

        cell_size = min(layout["content_w"] - 2 * pad, avail_h * 0.85) / 9
        grid_size = cell_size * 9

        # Vertical centering
        top_offset = max(0, (avail_h - grid_size) / 2)
        grid_top_y = avail_top - top_offset
        start_x = layout["content_x"] + (layout["content_w"] - grid_size) / 2
        start_y = grid_top_y - grid_size

        # Light background
        c.setFillColorRGB(0.97, 0.97, 0.97)
        c.rect(start_x - 3, start_y - 3, grid_size + 6, grid_size + 6, fill=1, stroke=0)

        # Draw cells
        for r in range(9):
            for col in range(9):
                cx = start_x + col * cell_size
                cy = start_y + (8 - r) * cell_size
                # Cell border
                c.setStrokeColorRGB(0.75, 0.75, 0.75)
                c.setLineWidth(0.5)
                c.rect(cx, cy, cell_size, cell_size)
                val = grid[r][col] if grid else 0
                if val != 0:
                    c.setFont(_f("Lato-Bold"), int(cell_size * 0.55))
                    c.setFillColorRGB(0.08, 0.08, 0.08)
                    c.drawCentredString(
                        cx + cell_size / 2, cy + cell_size * 0.2, str(val)
                    )

        # Bold 3x3 box borders
        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setLineWidth(2.0)
        for i in range(4):
            x = start_x + i * 3 * cell_size
            c.line(x, start_y, x, start_y + grid_size)
            y = start_y + i * 3 * cell_size
            c.line(start_x, y, start_x + grid_size, y)

    def _add_maze_page(
        self, c: rl_canvas.Canvas, puzzle: Dict, page_num: int
    ) -> None:
        layout = self._setup_page()
        grid = puzzle.get("grid", [])
        entrance = puzzle.get("entrance", (1, 0))
        exit_cell = puzzle.get("exit", (0, 0))

        if not grid:
            return

        rows = len(grid)
        cols = len(grid[0]) if rows else 0

        # Page background and themed border
        self._draw_page_background(c, layout)
        self._draw_themed_border(c, layout)

        # Themed header
        line_y = self._draw_themed_header(c, f"Maze {page_num - self._puzzle_idx_offset}", layout)

        # Inner padding and vertical centering
        pad = _INNER_PAD
        avail_top = line_y - 8
        avail_bottom = layout["content_y"] + pad
        avail_h = avail_top - avail_bottom
        inner_w = layout["content_w"] - 2 * pad

        legend_h = 20
        gap = 10
        max_maze_h = avail_h - legend_h - gap
        available = min(inner_w, max_maze_h * 0.88)
        cell_size = available / max(rows, cols)
        maze_w = cell_size * cols
        maze_h = cell_size * rows

        # Vertical centering
        total_content_h = maze_h + gap + legend_h
        top_offset = max(0, (avail_h - total_content_h) / 2)
        maze_top_y = avail_top - top_offset

        start_x = layout["content_x"] + (layout["content_w"] - maze_w) / 2
        start_y = maze_top_y - maze_h

        for r, row in enumerate(grid):
            for col, cell in enumerate(row):
                x = start_x + col * cell_size
                y = start_y + (rows - r - 1) * cell_size
                if cell == 1:
                    c.setFillColorRGB(0.15, 0.15, 0.15)
                    c.rect(x, y, cell_size, cell_size, fill=1, stroke=0)
                else:
                    c.setFillColorRGB(1, 1, 1)
                    c.rect(x, y, cell_size, cell_size, fill=1, stroke=0)

        # Mark entrance and exit
        er, ec = entrance
        c.setFillColorRGB(0.1, 0.7, 0.1)
        ex = start_x + ec * cell_size
        ey = start_y + (rows - er - 1) * cell_size
        c.rect(ex, ey, cell_size, cell_size, fill=1, stroke=0)

        xr, xc = exit_cell
        c.setFillColorRGB(0.8, 0.1, 0.1)
        xx = start_x + xc * cell_size
        xy = start_y + (rows - xr - 1) * cell_size
        c.rect(xx, xy, cell_size, cell_size, fill=1, stroke=0)

        # Outer border
        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setLineWidth(1.5)
        c.rect(start_x, start_y, maze_w, maze_h)

        # Legend with coloured squares matching entrance/exit markers
        legend_y = start_y - gap - 8
        lx = layout["content_x"] + pad
        sq = 8  # legend swatch size

        # Green square + "Entrance"
        c.setFillColorRGB(0.1, 0.7, 0.1)
        c.rect(lx, legend_y - 1, sq, sq, fill=1, stroke=0)
        c.setFont(_f("Lato"), 8)
        c.setFillColorRGB(0.3, 0.3, 0.3)
        c.drawString(lx + sq + 4, legend_y, "= Entrance")

        # Red square + "Exit"
        ex_offset = lx + sq + 4 + c.stringWidth("= Entrance", _f("Lato"), 8) + 16
        c.setFillColorRGB(0.8, 0.1, 0.1)
        c.rect(ex_offset, legend_y - 1, sq, sq, fill=1, stroke=0)
        c.setFillColorRGB(0.3, 0.3, 0.3)
        c.drawString(ex_offset + sq + 4, legend_y, "= Exit")

    def _add_crossword_page(
        self, c: rl_canvas.Canvas, puzzle: Dict, page_num: int
    ) -> None:
        layout = self._setup_page()
        grid = puzzle.get("grid", [])
        across_clues = puzzle.get("across_clues", {})
        down_clues = puzzle.get("down_clues", {})

        if not grid:
            return

        rows = len(grid)
        cols = len(grid[0]) if rows else 0

        # Page background and themed border
        self._draw_page_background(c, layout)
        self._draw_themed_border(c, layout)

        # Themed header
        line_y = self._draw_themed_header(c, f"Crossword {page_num - self._puzzle_idx_offset}", layout)

        # Inner padding from content box edges
        pad = _INNER_PAD
        inner_x = layout["content_x"] + pad
        inner_w = layout["content_w"] - 2 * pad
        avail_top = line_y - 8
        avail_bottom = layout["content_y"] + pad
        avail_h = avail_top - avail_bottom

        # --- Measure grid ---
        max_grid_h = avail_h * 0.50
        cell_size = min(inner_w / cols, max_grid_h / rows)
        grid_w = cell_size * cols
        grid_h = cell_size * rows

        # --- Measure clue block height ---
        clue_font = _f("Lato")
        clue_size = 8
        clue_header_size = 10
        clue_line_h = clue_size + 4
        col_w = inner_w / 2 - 5
        gap_between = 18

        def _count_clue_h(clues: Dict) -> float:
            h = clue_header_size + 6
            for num in sorted(clues.keys()):
                _, clue_text = clues[num]
                text = f"{num}. {clue_text}"
                words = text.split()
                current = ""
                for w in words:
                    test = f"{current} {w}".strip()
                    if c.stringWidth(test, clue_font, clue_size) <= col_w:
                        current = test
                    else:
                        if current:
                            h += clue_line_h
                        current = w
                if current:
                    h += clue_line_h
            return h

        across_h = _count_clue_h(across_clues)
        down_h = _count_clue_h(down_clues)
        clue_block_h = max(across_h, down_h)

        # --- Vertical centering ---
        total_content_h = grid_h + gap_between + clue_block_h
        if total_content_h <= avail_h:
            top_offset = (avail_h - total_content_h) / 2
        else:
            top_offset = 0

        grid_top_y = avail_top - top_offset

        # Grid position (centred horizontally)
        start_x = layout["content_x"] + (layout["content_w"] - grid_w) / 2
        start_y = grid_top_y - grid_h

        # Draw cells
        for r, row in enumerate(grid):
            for col, cell in enumerate(row):
                x = start_x + col * cell_size
                y = start_y + (rows - r - 1) * cell_size
                if cell == "#":
                    c.setFillColorRGB(0.1, 0.1, 0.1)
                    c.rect(x, y, cell_size, cell_size, fill=1, stroke=0)
                else:
                    c.setFillColorRGB(1, 1, 1)
                    c.setStrokeColorRGB(0.5, 0.5, 0.5)
                    c.setLineWidth(0.5)
                    c.rect(x, y, cell_size, cell_size, fill=1, stroke=1)

        # --- Draw clues with inner padding and word wrap ---
        clue_start_y = start_y - gap_between
        down_x = inner_x + inner_w / 2 + 5

        def _draw_clue_col(clues: Dict, x_pos: float, label: str) -> None:
            y = clue_start_y
            c.setFont(_f("Lato-Bold"), clue_header_size)
            c.setFillColorRGB(*self._primary_rgb)
            c.drawString(x_pos, y, label)
            y -= clue_header_size + 4
            c.setFont(clue_font, clue_size)
            c.setFillColorRGB(0.15, 0.15, 0.15)
            for num in sorted(clues.keys()):
                _, clue_text = clues[num]
                text = f"{num}. {clue_text}"
                words = text.split()
                current = ""
                for w in words:
                    test = f"{current} {w}".strip()
                    if c.stringWidth(test, clue_font, clue_size) <= col_w:
                        current = test
                    else:
                        if current and y >= avail_bottom:
                            c.drawString(x_pos, y, current)
                            y -= clue_line_h
                        current = w
                if current and y >= avail_bottom:
                    c.drawString(x_pos, y, current)
                    y -= clue_line_h

        _draw_clue_col(across_clues, inner_x, "ACROSS")
        _draw_clue_col(down_clues, down_x, "DOWN")

    def _add_samurai_sudoku_page(
        self, c: rl_canvas.Canvas, puzzle: Dict, page_num: int
    ) -> None:
        """Render a Samurai Sudoku page (five overlapping 9×9 grids).

        Layout: 5 grids in a cross pattern across 2 pages.
        Page 1: top-left, top-right, centre grids.
        Page 2: bottom-left, bottom-right grids.
        """
        layout = self._setup_page()
        grids = puzzle.get("grids", [])
        if not grids:
            self._add_sudoku_page(c, puzzle, page_num)
            return

        # Page background and themed border
        self._draw_page_background(c, layout)
        self._draw_themed_border(c, layout)

        # Themed header
        line_y = self._draw_themed_header(c, f"Samurai Sudoku {page_num - self._puzzle_idx_offset}", layout)

        # Grid sizing — fit 2 side-by-side with a small gap
        avail_w = layout["content_w"]
        avail_h = layout["content_h"] - 50
        gap = 10
        grid_area_w = (avail_w - gap) / 2
        rows = cols = 9
        cell = min(grid_area_w / cols, (avail_h / 2 - gap) / rows)
        grid_w = cell * cols
        grid_h = cell * rows

        # Grid positions for page 1: top-left (0), top-right (1), centre (2)
        base_x = layout["content_x"]
        base_y = self._page_h - layout["top"] - 40

        positions_p1 = []
        # Top-left grid
        positions_p1.append((base_x, base_y - grid_h))
        # Top-right grid
        positions_p1.append((base_x + grid_w + gap, base_y - grid_h))
        # Centre grid — below, centered
        centre_x = base_x + (avail_w - grid_w) / 2
        positions_p1.append((centre_x, base_y - grid_h * 2 - gap))

        grid_indices_p1 = [0, 1, 2]
        labels_p1 = ["Top-Left", "Top-Right", "Centre"]

        for idx, gi in enumerate(grid_indices_p1):
            if gi >= len(grids):
                continue
            g = grids[gi]
            grid_data = g.get("puzzle", [])
            diff = g.get("difficulty", "medium")
            sx, sy = positions_p1[idx]

            # Label
            c.setFont(_f("Lato"), 8)
            c.setFillColorRGB(0.5, 0.5, 0.5)
            c.drawCentredString(sx + grid_w / 2, sy - 12,
                                f"{labels_p1[idx]} — {diff.title()}")

            self._draw_sudoku_grid(c, grid_data, sx, sy, cell, rows, cols)

        # Page 2: bottom-left (3), bottom-right (4)
        if len(grids) > 3:
            c.showPage()
            c.setPageSize((self._page_w, self._page_h))
            layout = self._setup_page()
            self._draw_page_background(c, layout)
            self._draw_themed_border(c, layout)
            self._draw_themed_header(c, f"Samurai Sudoku {page_num - self._puzzle_idx_offset} (cont.)", layout)

            positions_p2 = [
                (base_x, base_y - grid_h),
                (base_x + grid_w + gap, base_y - grid_h),
            ]
            labels_p2 = ["Bottom-Left", "Bottom-Right"]

            for idx, gi in enumerate([3, 4]):
                if gi >= len(grids):
                    continue
                g = grids[gi]
                grid_data = g.get("puzzle", [])
                diff = g.get("difficulty", "medium")
                sx, sy = positions_p2[idx]

                c.setFont(_f("Lato"), 8)
                c.setFillColorRGB(0.5, 0.5, 0.5)
                c.drawCentredString(sx + grid_w / 2, sy - 12,
                                    f"{labels_p2[idx]} — {diff.title()}")

                self._draw_sudoku_grid(c, grid_data, sx, sy, cell, rows, cols)

    def _draw_sudoku_grid(
        self, c: rl_canvas.Canvas, grid: list,
        sx: float, sy: float, cell: float,
        rows: int = 9, cols: int = 9,
    ) -> None:
        """Render a single 9x9 sudoku grid at the given position."""
        grid_w = cell * cols
        grid_h = cell * rows

        for r in range(rows):
            for col_idx in range(cols):
                x = sx + col_idx * cell
                y = sy + (rows - r - 1) * cell
                c.setStrokeColorRGB(0.6, 0.6, 0.6)
                c.setLineWidth(0.3)
                c.rect(x, y, cell, cell, fill=0, stroke=1)
                val = grid[r][col_idx] if r < len(grid) and col_idx < len(grid[r]) else 0
                if val != 0:
                    c.setFont(_f("Lato-Bold"), max(8, int(cell * 0.55)))
                    c.setFillColorRGB(0.1, 0.1, 0.1)
                    c.drawCentredString(x + cell / 2, y + cell * 0.25, str(val))

        # Bold lines for 3×3 boxes
        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setLineWidth(1.5)
        for i in range(0, 10, 3):
            c.line(sx + i * cell, sy, sx + i * cell, sy + grid_h)
            c.line(sx, sy + i * cell, sx + grid_w, sy + i * cell)

    def _add_solutions_section(
        self,
        c: rl_canvas.Canvas,
        puzzles: List[Dict],
        puzzle_type: str,
        start_page: int,
    ) -> None:
        """Render compact solution grids at the back of the book."""
        layout = self._setup_page()
        cx = self._page_w / 2
        h = self._page_h
        mid_y = h / 2

        # ── Decorative Solutions Divider Page ──
        # Upper decorative line
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(2.0)
        c.line(cx - 100, mid_y + 60, cx + 100, mid_y + 60)

        # Niche icon centred above title
        if self._niche_display:
            self._draw_niche_icon(c, cx, mid_y + 40, 12, self._primary_rgb)

        # "SOLUTIONS" title
        c.setFont(_f("Oswald-Bold"), 36)
        c.setFillColorRGB(*self._primary_rgb)
        c.drawCentredString(cx, mid_y + 5, "SOLUTIONS")

        # Lower decorative line with diamond ornament
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(2.0)
        c.line(cx - 100, mid_y - 10, cx + 100, mid_y - 10)

        # Diamond ornament
        c.setFillColorRGB(*self._accent_rgb)
        p = c.beginPath()
        p.moveTo(cx, mid_y - 10 + 6)
        p.lineTo(cx + 6, mid_y - 10)
        p.lineTo(cx, mid_y - 10 - 6)
        p.lineTo(cx - 6, mid_y - 10)
        p.close()
        c.drawPath(p, fill=1, stroke=0)

        # Subtitle with niche name
        if self._niche_display:
            c.setFont(_f("Lato-Italic"), 13)
            c.setFillColorRGB(0.45, 0.45, 0.45)
            c.drawCentredString(cx, mid_y - 35, f"{self._niche_display} Puzzle Answers")

        c.setFont(_f("Lato"), 10)
        c.setFillColorRGB(0.55, 0.55, 0.55)
        c.drawCentredString(cx, mid_y - 55, "Check your answers on the following pages")

        c.showPage()

        per_row = 2
        per_page = 4
        batch: List[Tuple[int, Dict]] = list(enumerate(puzzles, start=1))

        for page_start in range(0, len(batch), per_page):
            chunk = batch[page_start : page_start + per_page]
            for i, (puzzle_num, puzzle) in enumerate(chunk):
                col = i % per_row
                row = i // per_row
                area_w = layout["content_w"] / per_row - 10
                area_h = (layout["content_h"] - 40) / (per_page // per_row) - 10
                ox = layout["content_x"] + col * (area_w + 10)
                oy = (
                    self._page_h
                    - layout["top"]
                    - 40
                    - row * (area_h + 10)
                    - area_h
                )

                c.setFont(_f("Lato-Bold"), 8)
                c.setFillColorRGB(0.3, 0.3, 0.3)
                c.drawString(ox, oy + area_h + 2, f"#{puzzle_num}")

                if puzzle_type == "sudoku":
                    sol_grid = puzzle.get("solution", [])
                    self._draw_mini_sudoku(c, sol_grid, ox, oy, area_w, area_h)
                elif puzzle_type == "word_search":
                    self._draw_mini_word_search(c, puzzle, ox, oy, area_w, area_h)
                elif puzzle_type == "maze":
                    self._draw_mini_maze(c, puzzle, ox, oy, area_w, area_h)
                elif puzzle_type == "crossword":
                    self._draw_mini_crossword(c, puzzle, ox, oy, area_w, area_h)

            c.showPage()

    def _add_notes_page(self, c: rl_canvas.Canvas) -> None:
        """Add a lined notes page for readers to jot down thoughts."""
        layout = self._setup_page()
        cx = self._page_w / 2
        y = self._page_h - layout["top"] - 30

        c.setFont(_f("Merriweather-Bold"), 18)
        c.setFillColorRGB(*self._primary_rgb)
        c.drawCentredString(cx, y, "Notes")
        y -= 10

        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(1)
        c.line(cx - 40, y, cx + 40, y)
        y -= 30

        # Draw ruled lines
        x_left = layout["content_x"] + 10
        x_right = layout["content_x"] + layout["content_w"] - 10
        c.setStrokeColorRGB(0.82, 0.82, 0.82)
        c.setLineWidth(0.4)
        while y > layout["content_y"] + 20:
            c.line(x_left, y, x_right, y)
            y -= 24

        c.showPage()

    def _add_cross_promotion_page(self, c: rl_canvas.Canvas) -> None:
        """Add a page advertising other books in the cluster."""
        layout = self._setup_page()
        cx = self._page_w / 2
        w = self._page_w
        h = self._page_h

        # Header
        c.setFont(_f("Oswald-Bold"), 22)
        c.setFillColorRGB(*self._primary_rgb)
        header_y = h - layout["top"] - 20
        c.drawCentredString(cx, header_y, f"Also Available from {self.author}")

        # Decorative line
        c.setStrokeColorRGB(*self._accent_rgb)
        c.setLineWidth(1.5)
        c.line(cx - 120, header_y - 12, cx + 120, header_y - 12)

        # Subtitle
        y = header_y - 40
        c.setFont(_f("Merriweather"), 11)
        c.setFillColorRGB(0.35, 0.35, 0.35)
        c.drawCentredString(cx, y, "Check out these other puzzle books in our collection!")
        y -= 35

        x = layout["content_x"] + 10
        max_w = layout["content_w"] - 20

        for book in self._sibling_books[:12]:  # Cap at 12 entries
            title = book.get("title", "Puzzle Book")
            badge = book.get("badge_label", "")

            # Book title
            c.setFont(_f("Lato-Bold"), 11)
            c.setFillColorRGB(*self._primary_rgb)
            c.drawString(x + 15, y, title)

            # Badge on the right
            if badge:
                c.setFont(_f("Lato"), 8)
                c.setFillColorRGB(0.5, 0.5, 0.5)
                badge_w = c.stringWidth(badge, _f("Lato"), 8)
                c.drawString(x + max_w - badge_w, y, badge)

            # Bullet dot
            c.setFillColorRGB(*self._accent_rgb)
            c.circle(x + 5, y + 3, 3, fill=1, stroke=0)

            y -= 22
            if y < layout["content_y"] + 40:
                break

        # Footer text
        c.setFont(_f("Lato-Italic"), 9)
        c.setFillColorRGB(0.5, 0.5, 0.5)
        c.drawCentredString(cx, layout["content_y"] + 10,
                            f"Search for \"{self.author}\" on Amazon to find all our books.")

        c.showPage()

    def _add_page_number(
        self, c: rl_canvas.Canvas, num: int, total: int
    ) -> None:
        """Draw a styled page number with niche branding."""
        cx = self._page_w / 2
        y = _BOTTOM * inch + 4  # just above the bottom margin boundary

        # Niche-themed footer line above page number
        if self._niche_display:
            footer_y = y + 14
            niche_font = _f("Lato")
            niche_size = 6
            c.setFont(niche_font, niche_size)
            niche_w = c.stringWidth(self._niche_display, niche_font, niche_size)
            c.setFillColorRGB(0.72, 0.72, 0.72)
            c.drawCentredString(cx, footer_y, self._niche_display)
            # Short decorative lines flanking niche name
            gap = 4
            c.setStrokeColorRGB(0.82, 0.82, 0.82)
            c.setLineWidth(0.3)
            c.line(cx - niche_w / 2 - gap - 25, footer_y + 3,
                   cx - niche_w / 2 - gap, footer_y + 3)
            c.line(cx + niche_w / 2 + gap, footer_y + 3,
                   cx + niche_w / 2 + gap + 25, footer_y + 3)

        # Page number
        label = str(num) if total == 0 else f"{num} / {total}"
        c.setFont(_f("Lato"), 9)
        c.setFillColorRGB(0.45, 0.45, 0.45)
        tw = c.stringWidth(label, _f("Lato"), 9)
        c.drawCentredString(cx, y, label)

        # Thin accent dashes beside page number
        c.setStrokeColorRGB(*self._accent_rgb, alpha=0.3)
        c.setLineWidth(0.5)
        c.line(cx - tw / 2 - 15, y + 4, cx - tw / 2 - 3, y + 4)
        c.line(cx + tw / 2 + 3, y + 4, cx + tw / 2 + 15, y + 4)

    # ------------------------------------------------------------------
    # Mini solution renderers
    # ------------------------------------------------------------------

    def _draw_mini_sudoku(
        self,
        c: rl_canvas.Canvas,
        grid: List[List[int]],
        ox: float,
        oy: float,
        w: float,
        h: float,
    ) -> None:
        if not grid:
            return
        cell = min(w, h) / 9
        for r in range(9):
            for col in range(9):
                cx = ox + col * cell
                cy = oy + (8 - r) * cell
                c.setStrokeColorRGB(0.7, 0.7, 0.7)
                c.setLineWidth(0.3)
                c.rect(cx, cy, cell, cell)
                val = grid[r][col]
                if val:
                    c.setFont(_f("Lato-Bold"), max(4, int(cell * 0.55)))
                    c.setFillColorRGB(0.1, 0.1, 0.1)
                    c.drawCentredString(cx + cell / 2, cy + cell * 0.15, str(val))
        c.setStrokeColorRGB(0.1, 0.1, 0.1)
        c.setLineWidth(1.2)
        for i in range(4):
            c.line(ox + i * 3 * cell, oy, ox + i * 3 * cell, oy + 9 * cell)
            c.line(ox, oy + i * 3 * cell, ox + 9 * cell, oy + i * 3 * cell)

    def _draw_mini_word_search(
        self,
        c: rl_canvas.Canvas,
        puzzle: Dict,
        ox: float,
        oy: float,
        w: float,
        h: float,
    ) -> None:
        grid = puzzle.get("grid", [])
        answer_key = puzzle.get("answer_key", {})
        if not grid:
            return
        rows = len(grid)
        cols = len(grid[0])
        cell = min(w / cols, h / rows)
        highlighted = set()
        for coords in answer_key.values():
            highlighted.update(coords)

        for r, row in enumerate(grid):
            for col, letter in enumerate(row):
                px = ox + col * cell
                py = oy + (rows - r - 1) * cell
                if (r, col) in highlighted:
                    c.setFillColorRGB(0.9, 0.9, 0.3)
                    c.rect(px, py, cell, cell, fill=1, stroke=0)
                c.setFont(_f("Lato-Bold"), max(4, int(cell * 0.6)))
                c.setFillColorRGB(0.1, 0.1, 0.1)
                c.drawCentredString(px + cell / 2, py + cell * 0.15, letter)

    def _draw_mini_maze(
        self,
        c: rl_canvas.Canvas,
        puzzle: Dict,
        ox: float,
        oy: float,
        w: float,
        h: float,
    ) -> None:
        grid = puzzle.get("grid", [])
        solution = puzzle.get("solution_path", [])
        if not grid:
            return
        rows = len(grid)
        cols = len(grid[0])
        cell = min(w / cols, h / rows)
        sol_set = set(solution)

        for r, row in enumerate(grid):
            for col, cell_val in enumerate(row):
                px = ox + col * cell
                py = oy + (rows - r - 1) * cell
                if cell_val == 1:
                    c.setFillColorRGB(0.2, 0.2, 0.2)
                    c.rect(px, py, cell, cell, fill=1, stroke=0)
                elif (r, col) in sol_set:
                    c.setFillColorRGB(0.3, 0.7, 0.3)
                    c.rect(px, py, cell, cell, fill=1, stroke=0)

    def _draw_mini_crossword(
        self,
        c: rl_canvas.Canvas,
        puzzle: Dict,
        ox: float,
        oy: float,
        w: float,
        h: float,
    ) -> None:
        solution = puzzle.get("solution", [])
        if not solution:
            return
        rows = len(solution)
        cols = len(solution[0])
        cell = min(w / cols, h / rows)

        for r, row in enumerate(solution):
            for col, letter in enumerate(row):
                px = ox + col * cell
                py = oy + (rows - r - 1) * cell
                if letter == "#" or letter == ".":
                    c.setFillColorRGB(0.1, 0.1, 0.1)
                    c.rect(px, py, cell, cell, fill=1, stroke=0)
                else:
                    c.setFillColorRGB(1, 1, 1)
                    c.setStrokeColorRGB(0.6, 0.6, 0.6)
                    c.setLineWidth(0.3)
                    c.rect(px, py, cell, cell, fill=1, stroke=1)
                    c.setFont(_f("Lato-Bold"), max(4, int(cell * 0.55)))
                    c.setFillColorRGB(0.1, 0.1, 0.1)
                    c.drawCentredString(px + cell / 2, py + cell * 0.15, letter)

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def _draw_centered_wrapped(
        self,
        c: rl_canvas.Canvas,
        text: str,
        cx: float,
        y: float,
        font_size: float,
        max_width: float,
    ) -> None:
        """Draw text centred and word-wrapped within max_width."""
        words = text.split()
        lines: List[str] = []
        current = ""
        # Detect which font is currently set on the canvas
        current_font = c._fontname if hasattr(c, '_fontname') else _f("Lato-Bold")
        for word in words:
            test = f"{current} {word}".strip()
            if c.stringWidth(test, current_font, font_size) <= max_width:
                current = test
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)

        for line in lines:
            c.drawCentredString(cx, y, line)
            y -= font_size * 1.2
