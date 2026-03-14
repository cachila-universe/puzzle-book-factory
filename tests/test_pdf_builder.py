"""Tests for PDFBuilder."""

import os

import pytest

from src.layout.pdf_builder import PDFBuilder
from src.generators.word_search import WordSearchGenerator
from src.generators.sudoku import SudokuGenerator


WORDS = ["GARDEN", "FLOWER", "WATER", "SOIL", "SEED"]


def _word_search_puzzles():
    gen = WordSearchGenerator(seed=1)
    return [gen.generate(WORDS)]


def _sudoku_puzzles():
    gen = SudokuGenerator(difficulty="easy", seed=1)
    return [gen.generate()]


def test_pdf_created(tmp_path):
    """PDFBuilder.build() creates the output file."""
    out = str(tmp_path / "test_output.pdf")
    builder = PDFBuilder(output_path=out, title="Test Book")
    builder.build(_word_search_puzzles(), "word_search", "gardening")
    assert os.path.exists(out)


def test_pdf_nonempty(tmp_path):
    """Output PDF file has more than 1000 bytes."""
    out = str(tmp_path / "nonempty.pdf")
    builder = PDFBuilder(output_path=out, title="Size Test")
    builder.build(_word_search_puzzles(), "word_search", "gardening")
    assert os.path.getsize(out) > 1000


def test_pdf_is_valid_pdf(tmp_path):
    """Output file starts with the %PDF magic bytes."""
    out = str(tmp_path / "valid.pdf")
    builder = PDFBuilder(output_path=out, title="PDF Check")
    builder.build(_word_search_puzzles(), "word_search", "gardening")
    with open(out, "rb") as fh:
        header = fh.read(4)
    assert header == b"%PDF"


def test_word_search_pdf(tmp_path):
    """Word-search PDF is generated without errors and is non-empty."""
    out = str(tmp_path / "word_search.pdf")
    builder = PDFBuilder(output_path=out, title="Word Search Test")
    builder.build(_word_search_puzzles(), "word_search", "gardening")
    assert os.path.getsize(out) > 0


def test_sudoku_pdf(tmp_path):
    """Sudoku PDF is generated without errors and is non-empty."""
    out = str(tmp_path / "sudoku.pdf")
    builder = PDFBuilder(output_path=out, title="Sudoku Test")
    builder.build(_sudoku_puzzles(), "sudoku", "general")
    assert os.path.getsize(out) > 0
