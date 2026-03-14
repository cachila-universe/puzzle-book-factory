"""Sudoku puzzle generator with backtracking solver."""

import copy
import random
from typing import Dict, List, Optional


DIFFICULTY_REMOVALS = {
    "easy": 30,
    "medium": 45,
    "hard": 55,
}


class SudokuGenerator:
    """Generates Sudoku puzzles with varying difficulty levels."""

    def __init__(self, difficulty: str = "medium", seed: Optional[int] = None) -> None:
        if difficulty not in DIFFICULTY_REMOVALS:
            raise ValueError(
                f"difficulty must be one of {list(DIFFICULTY_REMOVALS.keys())}"
            )
        self.difficulty = difficulty
        self._rng = random.Random(seed)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self) -> Dict:
        """Generate a Sudoku puzzle and its solution.

        Returns:
            Dict with keys: puzzle (9x9 list), solution (9x9 list), difficulty (str).
        """
        solution = self._generate_solution()
        removal_count = DIFFICULTY_REMOVALS[self.difficulty]
        puzzle = self._remove_numbers(copy.deepcopy(solution), removal_count)

        return {
            "puzzle": puzzle,
            "solution": solution,
            "difficulty": self.difficulty,
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _generate_solution(self) -> List[List[int]]:
        """Create a valid, completely filled 9x9 Sudoku grid."""
        grid = [[0] * 9 for _ in range(9)]
        self._fill_grid(grid)
        return grid

    def _fill_grid(self, grid: List[List[int]]) -> bool:
        """Fill the grid using backtracking with shuffled number order."""
        for row in range(9):
            for col in range(9):
                if grid[row][col] == 0:
                    numbers = list(range(1, 10))
                    self._rng.shuffle(numbers)
                    for num in numbers:
                        if self._is_valid(grid, row, col, num):
                            grid[row][col] = num
                            if self._fill_grid(grid):
                                return True
                            grid[row][col] = 0
                    return False
        return True

    def _is_valid(
        self, grid: List[List[int]], row: int, col: int, num: int
    ) -> bool:
        """Return True if placing num at (row, col) is valid."""
        if num in grid[row]:
            return False
        if num in [grid[r][col] for r in range(9)]:
            return False
        box_r, box_c = (row // 3) * 3, (col // 3) * 3
        for r in range(box_r, box_r + 3):
            for c in range(box_c, box_c + 3):
                if grid[r][c] == num:
                    return False
        return True

    def _remove_numbers(
        self, grid: List[List[int]], count: int
    ) -> List[List[int]]:
        """Remove `count` numbers from the grid while keeping a unique solution."""
        cells = [(r, c) for r in range(9) for c in range(9)]
        self._rng.shuffle(cells)
        removed = 0
        for row, col in cells:
            if removed >= count:
                break
            backup = grid[row][col]
            grid[row][col] = 0
            test = copy.deepcopy(grid)
            if self._count_solutions(test) != 1:
                grid[row][col] = backup
            else:
                removed += 1
        return grid

    def _solve(self, grid: List[List[int]]) -> bool:
        """Solve the grid in-place using backtracking; return True if solved."""
        for row in range(9):
            for col in range(9):
                if grid[row][col] == 0:
                    for num in range(1, 10):
                        if self._is_valid(grid, row, col, num):
                            grid[row][col] = num
                            if self._solve(grid):
                                return True
                            grid[row][col] = 0
                    return False
        return True

    def _count_solutions(self, grid: List[List[int]], limit: int = 2) -> int:
        """Count the number of solutions up to `limit` for performance."""
        for row in range(9):
            for col in range(9):
                if grid[row][col] == 0:
                    count = 0
                    for num in range(1, 10):
                        if self._is_valid(grid, row, col, num):
                            grid[row][col] = num
                            count += self._count_solutions(grid, limit - count)
                            grid[row][col] = 0
                            if count >= limit:
                                return count
                    return count
        return 1
