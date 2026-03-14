"""Tests for MazeGenerator."""

import pytest

from src.generators.maze import MazeGenerator


def test_maze_dimensions():
    """Grid dimensions must be (2*size+1) × (2*size+1)."""
    size = 10
    gen = MazeGenerator(size=size, seed=1)
    result = gen.generate()
    expected = 2 * size + 1
    assert len(result["grid"]) == expected
    assert all(len(row) == expected for row in result["grid"])


def test_entrance_exit_exist():
    """Entrance and exit keys are present and are 2-tuples."""
    result = MazeGenerator(seed=2).generate()
    entrance = result["entrance"]
    exit_cell = result["exit"]
    assert isinstance(entrance, tuple) and len(entrance) == 2
    assert isinstance(exit_cell, tuple) and len(exit_cell) == 2


def test_maze_solvable():
    """A non-empty solution path means the maze is solvable."""
    result = MazeGenerator(seed=3).generate()
    assert len(result["solution_path"]) > 0


def test_solution_path_valid():
    """Each consecutive pair in the solution path differs by exactly 1 step."""
    result = MazeGenerator(seed=4).generate()
    path = result["solution_path"]
    assert len(path) >= 2
    for (r1, c1), (r2, c2) in zip(path, path[1:]):
        assert abs(r1 - r2) + abs(c1 - c2) == 1, (
            f"Non-contiguous step: {(r1, c1)} → {(r2, c2)}"
        )


def test_solution_path_stays_in_grid():
    """Every cell in the solution path is within grid bounds and is open (0)."""
    result = MazeGenerator(seed=5).generate()
    grid = result["grid"]
    rows = len(grid)
    cols = len(grid[0])
    for r, c in result["solution_path"]:
        assert 0 <= r < rows and 0 <= c < cols
        assert grid[r][c] == 0, f"Path goes through a wall at ({r}, {c})"


def test_custom_size():
    """Size=10 produces a (21×21) grid."""
    result = MazeGenerator(size=10, seed=6).generate()
    assert len(result["grid"]) == 21


def test_with_seed():
    """Same seed produces identical grids and solution paths."""
    r1 = MazeGenerator(seed=99).generate()
    r2 = MazeGenerator(seed=99).generate()
    assert r1["grid"] == r2["grid"]
    assert r1["solution_path"] == r2["solution_path"]
