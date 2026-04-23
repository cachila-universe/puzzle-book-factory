"""Tests for sudoku variations: Window, Star, and Samurai."""
import pytest
from src.generators.sudoku import (
    WindowSudokuGenerator,
    StarSudokuGenerator,
    SamuraiSudokuGenerator,
)


# ====== Window Sudoku ======

class TestWindowSudoku:
    def test_grid_dimensions(self):
        gen = WindowSudokuGenerator(difficulty="easy", seed=42)
        result = gen.generate()
        assert len(result["puzzle"]) == 9
        assert all(len(row) == 9 for row in result["puzzle"])

    def test_solution_valid(self):
        gen = WindowSudokuGenerator(difficulty="medium", seed=42)
        result = gen.generate()
        sol = result["solution"]
        # Check rows
        for row in sol:
            assert set(row) == set(range(1, 10))
        # Check columns
        for col in range(9):
            assert set(sol[r][col] for r in range(9)) == set(range(1, 10))

    def test_variant_key(self):
        gen = WindowSudokuGenerator(difficulty="easy", seed=42)
        result = gen.generate()
        assert result["variant"] == "window"
        assert "window_regions" in result

    def test_window_regions_valid(self):
        gen = WindowSudokuGenerator(difficulty="medium", seed=42)
        result = gen.generate()
        sol = result["solution"]
        for region in result["window_regions"]:
            vals = [sol[r][c] for r, c in region]
            assert set(vals) == set(range(1, 10))

    def test_difficulty_levels(self):
        for diff in ["easy", "medium", "hard"]:
            gen = WindowSudokuGenerator(difficulty=diff, seed=42)
            result = gen.generate()
            assert result["difficulty"] == diff


# ====== Star Sudoku ======

class TestStarSudoku:
    def test_grid_dimensions(self):
        gen = StarSudokuGenerator(difficulty="easy", seed=42)
        result = gen.generate()
        assert len(result["puzzle"]) == 6
        assert all(len(row) == 6 for row in result["puzzle"])
        assert result["grid_size"] == 6

    def test_solution_valid(self):
        gen = StarSudokuGenerator(difficulty="medium", seed=42)
        result = gen.generate()
        sol = result["solution"]
        # Check rows
        for row in sol:
            assert set(row) == set(range(1, 7))
        # Check columns
        for col in range(6):
            assert set(sol[r][col] for r in range(6)) == set(range(1, 7))

    def test_variant_key(self):
        gen = StarSudokuGenerator(difficulty="easy", seed=42)
        result = gen.generate()
        assert result["variant"] == "star"
        assert "regions" in result

    def test_regions_valid(self):
        gen = StarSudokuGenerator(difficulty="medium", seed=42)
        result = gen.generate()
        sol = result["solution"]
        for region in result["regions"]:
            vals = [sol[r][c] for r, c in region]
            assert set(vals) == set(range(1, 7))

    def test_seed_reproducible(self):
        g1 = StarSudokuGenerator(difficulty="medium", seed=99)
        g2 = StarSudokuGenerator(difficulty="medium", seed=99)
        r1 = g1.generate()
        r2 = g2.generate()
        assert r1["solution"] == r2["solution"]


# ====== Samurai Sudoku ======

class TestSamuraiSudoku:
    def test_generates_five_grids(self):
        gen = SamuraiSudokuGenerator(difficulty="easy", seed=42)
        result = gen.generate()
        assert result["variant"] == "samurai"
        assert len(result["grids"]) == 5

    def test_each_grid_has_valid_structure(self):
        gen = SamuraiSudokuGenerator(difficulty="easy", seed=42)
        result = gen.generate()
        for grid_data in result["grids"]:
            sol = grid_data["solution"]
            assert len(sol) == 9
            for row in sol:
                assert len(row) == 9
                # All values should be 1-9
                assert all(1 <= v <= 9 for v in row)

    def test_difficulty_key(self):
        gen = SamuraiSudokuGenerator(difficulty="hard", seed=42)
        result = gen.generate()
        assert result["difficulty"] == "hard"

    def test_invalid_difficulty_raises(self):
        with pytest.raises(ValueError):
            SamuraiSudokuGenerator(difficulty="insane")
