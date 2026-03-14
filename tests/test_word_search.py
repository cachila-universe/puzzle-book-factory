"""Tests for WordSearchGenerator."""

import pytest

from src.generators.word_search import WordSearchGenerator


SAMPLE_WORDS = ["GARDEN", "FLOWER", "WATER", "SOIL", "SEED", "ROOT", "LEAF"]


def test_grid_dimensions():
    """Default grid is 15×15."""
    gen = WordSearchGenerator(seed=42)
    result = gen.generate(SAMPLE_WORDS)
    grid = result["grid"]
    assert len(grid) == 15
    assert all(len(row) == 15 for row in grid)


def test_words_placed():
    """All provided words (that fit) appear in the result's word list."""
    gen = WordSearchGenerator(seed=42)
    result = gen.generate(SAMPLE_WORDS)
    placed = set(result["words"])
    for word in SAMPLE_WORDS:
        assert word.upper() in placed


def test_answer_key_matches():
    """Answer key positions contain the correct letters for each word."""
    gen = WordSearchGenerator(seed=42)
    result = gen.generate(SAMPLE_WORDS)
    grid = result["grid"]
    for word, coords in result["answer_key"].items():
        letters = [grid[r][c] for r, c in coords]
        assert "".join(letters) == word, (
            f"Answer key mismatch for {word}: got {''.join(letters)}"
        )


def test_custom_grid_size():
    """A 12×12 grid produces a 12-row, 12-column result."""
    gen = WordSearchGenerator(grid_size=12, seed=7)
    result = gen.generate(SAMPLE_WORDS)
    grid = result["grid"]
    assert len(grid) == 12
    assert all(len(row) == 12 for row in grid)


def test_too_many_words_raises():
    """ValueError is raised when no words can be placed at all."""
    # grid_size=5, all words longer than 5 chars → nothing placed
    gen = WordSearchGenerator(grid_size=5, seed=1)
    with pytest.raises(ValueError):
        gen.generate(["ELEPHANT", "CROCODILE", "CATERPILLAR"])


def test_fill_empty_cells():
    """Every cell in the finished grid contains exactly one uppercase letter."""
    gen = WordSearchGenerator(seed=99)
    result = gen.generate(SAMPLE_WORDS)
    for row in result["grid"]:
        for cell in row:
            assert len(cell) == 1 and cell.isalpha() and cell.isupper()


def test_with_seed():
    """Same seed produces identical grids on two independent calls."""
    result1 = WordSearchGenerator(seed=123).generate(SAMPLE_WORDS)
    result2 = WordSearchGenerator(seed=123).generate(SAMPLE_WORDS)
    assert result1["grid"] == result2["grid"]
    assert result1["answer_key"] == result2["answer_key"]
