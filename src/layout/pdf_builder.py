"""PDF builder – assembles a complete KDP-compliant puzzle book interior."""

import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas as rl_canvas

# KDP margin constants (inches)
_GUTTER = 0.75
_OUTSIDE = 0.625
_TOP = 0.75
_BOTTOM = 0.75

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

    def __init__(
        self,
        output_path: str,
        title: str = "Puzzle Book",
        author: str = "Author",
        trim_size: Tuple[float, float] = (8.5, 11.0),
    ) -> None:
        self.output_path = output_path
        self.title = title
        self.author = author
        self.trim_size = trim_size
        self._page_w = trim_size[0] * inch
        self._page_h = trim_size[1] * inch
        self._total_pages = 0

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
        meta = metadata or {}
        title = meta.get("title", self.title)
        subtitle = meta.get("subtitle", "")
        description = meta.get("description", "")
        copyright_text = meta.get("copyright_notice", f"© {self.author}. All rights reserved.")
        disclosure_text = meta.get("disclosure_text", "")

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

        self._add_copyright_page(c, copyright_text, disclosure_text)
        c.showPage()
        page_num += 1

        self._add_instructions_page(c, puzzle_type)
        c.showPage()
        page_num += 1

        # Puzzle pages
        puzzle_start_page = page_num
        render_fn = {
            "word_search": self._add_word_search_page,
            "sudoku": self._add_sudoku_page,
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

        # Background band
        c.setFillColorRGB(0.24, 0.31, 0.42)
        c.rect(0, self._page_h * 0.3, self._page_w, self._page_h * 0.5, fill=1, stroke=0)

        c.setFillColorRGB(1, 1, 1)
        c.setFont("Helvetica-Bold", 36)
        self._draw_centered_wrapped(c, title, cx, self._page_h * 0.65, 36, self._page_w - 2 * inch)

        if subtitle:
            c.setFont("Helvetica", 18)
            c.setFillColorRGB(0.85, 0.85, 0.85)
            self._draw_centered_wrapped(c, subtitle, cx, self._page_h * 0.48, 18, self._page_w - 2 * inch)

        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.setFont("Helvetica-Oblique", 16)
        c.drawCentredString(cx, self._page_h * 0.12, author)

    def _add_copyright_page(
        self,
        c: rl_canvas.Canvas,
        copyright_text: str,
        disclosure_text: str,
    ) -> None:
        layout = self._setup_page()
        x = layout["content_x"]
        y = self._page_h - layout["top"] - 20

        c.setFont("Helvetica-Bold", 11)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(x, y, "Copyright Notice")
        y -= 20

        c.setFont("Helvetica", 9)
        for line in copyright_text.split("\n"):
            c.drawString(x, y, line)
            y -= 13

        if disclosure_text:
            y -= 20
            c.setFont("Helvetica-Bold", 11)
            c.drawString(x, y, "AI Disclosure")
            y -= 20
            c.setFont("Helvetica", 9)
            for line in disclosure_text.split("\n"):
                c.drawString(x, y, line)
                y -= 13

    def _add_instructions_page(
        self, c: rl_canvas.Canvas, puzzle_type: str
    ) -> None:
        layout = self._setup_page()
        instructions = _INSTRUCTIONS.get(puzzle_type, "Solve the puzzles and have fun!")
        cx = self._page_w / 2
        y = self._page_h - layout["top"] - 30

        c.setFont("Helvetica-Bold", 18)
        c.setFillColorRGB(0.15, 0.15, 0.15)
        c.drawCentredString(cx, y, "Instructions")
        y -= 30

        c.setFont("Helvetica", 11)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        for line in instructions.split("\n"):
            if line.startswith("HOW TO PLAY"):
                continue
            c.drawString(layout["content_x"], y, line)
            y -= 16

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

        # Available space
        content_w = layout["content_w"]
        content_h = layout["content_h"] * 0.65  # top 65% for grid

        cell_size = min(content_w / cols, content_h / rows)
        grid_w = cell_size * cols
        grid_h = cell_size * rows

        start_x = layout["content_x"] + (content_w - grid_w) / 2
        start_y = self._page_h - layout["top"] - grid_h - 30

        c.setFont("Helvetica-Bold", min(cell_size * 0.7, 11))
        c.setFillColorRGB(0.05, 0.05, 0.05)

        # Draw grid
        for r, row in enumerate(grid):
            for col, letter in enumerate(row):
                cx = start_x + col * cell_size + cell_size / 2
                cy = start_y + (rows - r - 1) * cell_size + cell_size * 0.3
                c.drawCentredString(cx, cy, letter)

        # Grid border
        c.setStrokeColorRGB(0.7, 0.7, 0.7)
        c.setLineWidth(0.5)
        c.rect(start_x, start_y, grid_w, grid_h)

        # Puzzle number
        c.setFont("Helvetica-Bold", 12)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawString(layout["content_x"], self._page_h - layout["top"] - 15, f"Puzzle #{page_num}")

        # Word list
        word_y = start_y - 25
        c.setFont("Helvetica-Bold", 10)
        c.drawString(layout["content_x"], word_y, "Find these words:")
        word_y -= 16

        c.setFont("Helvetica", 9)
        col_count = 4
        words_per_col = math.ceil(len(words) / col_count)
        col_width = content_w / col_count
        for i, word in enumerate(words):
            col_idx = i // words_per_col
            row_idx = i % words_per_col
            wx = layout["content_x"] + col_idx * col_width
            wy = word_y - row_idx * 14
            c.drawString(wx, wy, word)

    def _add_sudoku_page(
        self, c: rl_canvas.Canvas, puzzle: Dict, page_num: int
    ) -> None:
        layout = self._setup_page()
        grid = puzzle.get("puzzle", [])
        difficulty = puzzle.get("difficulty", "medium")

        cell_size = min(layout["content_w"], layout["content_h"] * 0.8) / 9
        grid_size = cell_size * 9
        start_x = layout["content_x"] + (layout["content_w"] - grid_size) / 2
        start_y = self._page_h - layout["top"] - 30 - grid_size

        # Puzzle number and difficulty
        c.setFont("Helvetica-Bold", 12)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawString(
            layout["content_x"],
            self._page_h - layout["top"] - 15,
            f"Puzzle #{page_num}  |  Difficulty: {difficulty.title()}",
        )

        # Draw cells
        for r in range(9):
            for col in range(9):
                cx = start_x + col * cell_size
                cy = start_y + (8 - r) * cell_size
                # Cell border
                c.setStrokeColorRGB(0.7, 0.7, 0.7)
                c.setLineWidth(0.5)
                c.rect(cx, cy, cell_size, cell_size)
                val = grid[r][col] if grid else 0
                if val != 0:
                    c.setFont("Helvetica-Bold", int(cell_size * 0.55))
                    c.setFillColorRGB(0.05, 0.05, 0.05)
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
        available = min(layout["content_w"], layout["content_h"] * 0.85)
        cell_size = available / max(rows, cols)

        start_x = layout["content_x"] + (layout["content_w"] - cell_size * cols) / 2
        start_y = self._page_h - layout["top"] - 30 - cell_size * rows

        c.setFont("Helvetica-Bold", 12)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawString(layout["content_x"], self._page_h - layout["top"] - 15, f"Maze #{page_num}")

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
        c.rect(start_x, start_y, cell_size * cols, cell_size * rows)

        c.setFont("Helvetica", 8)
        c.setFillColorRGB(0.3, 0.3, 0.3)
        c.drawString(layout["content_x"], start_y - 15, "▶ = Entrance   ★ = Exit")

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

        # Top half of page for grid
        grid_area_h = layout["content_h"] * 0.5
        cell_size = min(layout["content_w"] / cols, grid_area_h / rows)
        grid_w = cell_size * cols
        grid_h = cell_size * rows

        start_x = layout["content_x"] + (layout["content_w"] - grid_w) / 2
        start_y = self._page_h - layout["top"] - 30 - grid_h

        c.setFont("Helvetica-Bold", 12)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.drawString(layout["content_x"], self._page_h - layout["top"] - 15, f"Crossword #{page_num}")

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

        # Clues
        clue_y = start_y - 20
        col_w = layout["content_w"] / 2 - 10

        c.setFont("Helvetica-Bold", 10)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(layout["content_x"], clue_y, "ACROSS")
        clue_y -= 14
        c.setFont("Helvetica", 8)
        for num in sorted(across_clues.keys()):
            word, clue = across_clues[num]
            text = f"{num}. {clue}"
            c.drawString(layout["content_x"], clue_y, text[:70])
            clue_y -= 12
            if clue_y < layout["content_y"]:
                break

        down_x = layout["content_x"] + col_w + 10
        clue_y2 = start_y - 20
        c.setFont("Helvetica-Bold", 10)
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.drawString(down_x, clue_y2, "DOWN")
        clue_y2 -= 14
        c.setFont("Helvetica", 8)
        for num in sorted(down_clues.keys()):
            word, clue = down_clues[num]
            text = f"{num}. {clue}"
            c.drawString(down_x, clue_y2, text[:70])
            clue_y2 -= 12
            if clue_y2 < layout["content_y"]:
                break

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

        c.setFont("Helvetica-Bold", 20)
        c.setFillColorRGB(0.15, 0.15, 0.15)
        c.drawCentredString(cx, self._page_h - layout["top"] - 20, "SOLUTIONS")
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

                c.setFont("Helvetica-Bold", 8)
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

    def _add_page_number(
        self, c: rl_canvas.Canvas, num: int, total: int
    ) -> None:
        """Draw a centred page number in the footer."""
        c.setFont("Helvetica", 9)
        c.setFillColorRGB(0.5, 0.5, 0.5)
        label = str(num) if total == 0 else f"{num} / {total}"
        c.drawCentredString(self._page_w / 2, _BOTTOM * inch / 2, label)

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
                    c.setFont("Helvetica", max(4, int(cell * 0.55)))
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
                c.setFont("Helvetica", max(4, int(cell * 0.6)))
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
                    c.setFont("Helvetica", max(4, int(cell * 0.55)))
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
        for word in words:
            test = f"{current} {word}".strip()
            if c.stringWidth(test, "Helvetica-Bold", font_size) <= max_width:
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
