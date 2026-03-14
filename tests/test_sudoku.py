"""Tests for SudokuGenerator."""

import pytest

from src.generators.sudoku import SudokuGenerator, DIFFICULTY_REMOVALS


def _rows_valid(grid):
    """Return True if every row contains digits 1-9 exactly once."""
    for row in grid:
        if sorted(row) != list(range(1, 10)):
            return False
    return True


def _cols_valid(grid):
    """Return True if every column contains digits 1-9 exactly once."""
    for col in range(9):
        if sorted(grid[row][col] for row in range(9)) != list(range(1, 10)):
            return False
    return True


def _boxes_valid(grid):
    """Return True if every 3×3 box contains digits 1-9 exactly once."""
    for br in range(3):
        for bc in range(3):
            box = [
                grid[br * 3 + r][bc * 3 + c]
                for r in range(3)
                for c in range(3)
            ]
            if sorted(box) != list(range(1, 10)):
                return False
    return True


def test_grid_dimensions():
    """Solution and puzzle are both 9×9."""
    result = SudokuGenerator(seed=1).generate()
    assert len(result["solution"]) == 9
    assert all(len(row) == 9 for row in result["solution"])
    assert len(result["puzzle"]) == 9
    assert all(len(row) == 9 for row in result["puzzle"])


def test_solution_valid():
    """Solution has no duplicates in any row, column, or 3×3 box."""
    result = SudokuGenerator(seed=2).generate()
    sol = result["solution"]
    assert _rows_valid(sol)
    assert _cols_valid(sol)
    assert _boxes_valid(sol)


def test_puzzle_valid_subset():
    """Every non-zero cell in the puzzle matches the solution."""
    result = SudokuGenerator(seed=3).generate()
    puzzle = result["puzzle"]
    solution = result["solution"]
    for r in range(9):
        for c in range(9):
            if puzzle[r][c] != 0:
                assert puzzle[r][c] == solution[r][c]


def test_difficulty_easy():
    """Easy difficulty keeps at least 81 - 30 = 51 givens."""
    result = SudokuGenerator(difficulty="easy", seed=10).generate()
    givens = sum(1 for row in result["puzzle"] for cell in row if cell != 0)
    assert givens >= 81 - DIFFICULTY_REMOVALS["easy"]


def test_difficulty_medium():
    """Medium difficulty keeps at least 81 - 45 = 36 givens."""
    result = SudokuGenerator(difficulty="medium", seed=11).generate()
    givens = sum(1 for row in result["puzzle"] for cell in row if cell != 0)
    assert givens >= 81 - DIFFICULTY_REMOVALS["medium"]


def test_difficulty_hard():
    """Hard difficulty keeps at least 81 - 55 = 26 givens."""
    result = SudokuGenerator(difficulty="hard", seed=12).generate()
    givens = sum(1 for row in result["puzzle"] for cell in row if cell != 0)
    assert givens >= 81 - DIFFICULTY_REMOVALS["hard"]


def test_with_seed():
    """Same seed produces identical puzzle and solution."""
    r1 = SudokuGenerator(seed=42).generate()
    r2 = SudokuGenerator(seed=42).generate()
    assert r1["puzzle"] == r2["puzzle"]
    assert r1["solution"] == r2["solution"]
