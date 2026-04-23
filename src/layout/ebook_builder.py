"""Kindle ebook builder for reflowable puzzle content (crossword)."""

import os
from pathlib import Path
from typing import Dict, List, Optional
from html import escape


# Puzzle types that work as reflowable ebooks
EBOOK_COMPATIBLE_TYPES = {"crossword"}


class EbookBuilder:
    """Generates a self-contained HTML file suitable for KPF/Kindle conversion.

    Only crossword types produce readable ebooks — grid-based
    puzzles (word_search, sudoku, maze) require fixed-layout and are
    not supported here.
    """

    def __init__(
        self,
        output_path: str,
        title: str = "Puzzle Book",
        author: str = "Author",
        niche: str = "",
    ) -> None:
        self.output_path = output_path
        self.title = title
        self.author = author
        self.niche = niche

    def build_crossword(
        self,
        puzzles: List[Dict],
        metadata: Optional[Dict] = None,
    ) -> str:
        """Build an HTML ebook from crossword puzzles (clues only — no grid).

        Ebook crosswords present clues as a quiz; readers solve on paper
        or mentally, then check answers at the back.
        """
        meta = metadata or {}
        title = escape(meta.get("title", self.title))
        subtitle = escape(meta.get("subtitle", ""))

        sections: List[str] = []
        sections.append(self._title_page_html(title, subtitle))

        for idx, puzzle in enumerate(puzzles, start=1):
            sections.append(self._crossword_clues_html(idx, puzzle))

        sections.append(self._crossword_answers_html(puzzles))

        html = self._wrap_html(title, "\n".join(sections))
        os.makedirs(os.path.dirname(os.path.abspath(self.output_path)), exist_ok=True)
        Path(self.output_path).write_text(html, encoding="utf-8")
        return self.output_path

    # ------------------------------------------------------------------
    # HTML generators
    # ------------------------------------------------------------------

    def _wrap_html(self, title: str, body: str) -> str:
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{title}</title>
<style>
body {{ font-family: Georgia, serif; margin: 2em; line-height: 1.6; color: #222; }}
h1 {{ text-align: center; font-size: 2em; margin-top: 2em; }}
h2 {{ text-align: center; font-size: 1.3em; color: #555; }}
h3 {{ margin-top: 2em; border-bottom: 1px solid #ccc; padding-bottom: 0.3em; }}
.quiz {{ page-break-before: always; }}
.question {{ margin: 1em 0; }}
.choices {{ margin-left: 1.5em; }}
.answers {{ page-break-before: always; }}
.answer-item {{ margin: 0.3em 0; }}
</style>
</head>
<body>
{body}
</body>
</html>"""

    def _title_page_html(self, title: str, subtitle: str) -> str:
        sub = f"<h2>{subtitle}</h2>" if subtitle else ""
        author = escape(self.author)
        return f"""<div style="text-align:center; margin-top:30%;">
<h1>{title}</h1>
{sub}
<p style="margin-top:2em; color:#777;">by {author}</p>
</div>"""

    def _crossword_clues_html(self, puzzle_num: int, puzzle: Dict) -> str:
        lines = [f'<div class="quiz"><h3>Crossword {puzzle_num}</h3>']
        clues = puzzle.get("clues", {})
        for direction in ("across", "down"):
            dir_clues = clues.get(direction, {})
            if dir_clues:
                lines.append(f"<p><strong>{direction.upper()}</strong></p>")
                for num, clue in sorted(dir_clues.items(), key=lambda x: int(x[0]) if str(x[0]).isdigit() else 0):
                    lines.append(f'<p class="answer-item">{num}. {escape(str(clue))}</p>')
        lines.append("</div>")
        return "\n".join(lines)

    def _crossword_answers_html(self, puzzles: List[Dict]) -> str:
        lines = ['<div class="answers"><h3>Crossword Answers</h3>']
        for idx, puzzle in enumerate(puzzles, start=1):
            words = puzzle.get("words", [])
            if words:
                word_strs = ", ".join(escape(str(w)) for w in words[:20])
                lines.append(f"<p><strong>Puzzle {idx}:</strong> {word_strs}</p>")
        lines.append("</div>")
        return "\n".join(lines)
