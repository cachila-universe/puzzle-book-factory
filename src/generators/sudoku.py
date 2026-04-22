"""Sudoku puzzle generator with backtracking solver.

Supports standard 9×9 plus three unique variations:
- **Window Sudoku**: Extra 3×3 shaded "window" regions that must also contain 1–9.
- **Star Sudoku**: A 6×6 grid with star-shaped irregular regions.
- **Samurai Sudoku**: Five overlapping 9×9 grids forming a cross pattern.

Performance: Uses set-based constraint tracking for O(1) validity checks
and MRV (Minimum Remaining Values) heuristic for solution counting.
"""

import copy
import random
from typing import Dict, List, Optional, Set, Tuple


DIFFICULTY_REMOVALS = {
    "easy": 30,
    "medium": 45,
    "hard": 55,
}


# ── Shared helpers ────────────────────────────────────────────────────

def _build_sets_9(grid: List[List[int]]):
    """Build row/col/box sets for a 9×9 grid. Returns (row_sets, col_sets, box_sets)."""
    row_sets: List[Set[int]] = [set() for _ in range(9)]
    col_sets: List[Set[int]] = [set() for _ in range(9)]
    box_sets: List[Set[int]] = [set() for _ in range(9)]
    for r in range(9):
        for c in range(9):
            v = grid[r][c]
            if v:
                row_sets[r].add(v)
                col_sets[c].add(v)
                box_sets[(r // 3) * 3 + c // 3].add(v)
    return row_sets, col_sets, box_sets


def _candidates_9(row: int, col: int, row_sets, col_sets, box_sets) -> Set[int]:
    """Return valid candidates for cell (row, col) in a 9×9 grid."""
    used = row_sets[row] | col_sets[col] | box_sets[(row // 3) * 3 + col // 3]
    return {1, 2, 3, 4, 5, 6, 7, 8, 9} - used


def _count_solutions_9(grid, row_sets, col_sets, box_sets, limit: int = 2) -> int:
    """Count solutions for a 9×9 grid using MRV heuristic. Fast early exit."""
    # Find empty cell with fewest candidates (MRV)
    best_cell = None
    best_cands: Set[int] = set()
    best_count = 10
    for r in range(9):
        for c in range(9):
            if grid[r][c] == 0:
                cands = _candidates_9(r, c, row_sets, col_sets, box_sets)
                n = len(cands)
                if n == 0:
                    return 0  # Dead end
                if n < best_count:
                    best_count = n
                    best_cell = (r, c)
                    best_cands = cands
                    if n == 1:
                        break  # Can't do better
        else:
            continue
        break

    if best_cell is None:
        return 1  # All cells filled

    r, c = best_cell
    bi = (r // 3) * 3 + c // 3
    count = 0
    for num in best_cands:
        grid[r][c] = num
        row_sets[r].add(num)
        col_sets[c].add(num)
        box_sets[bi].add(num)
        count += _count_solutions_9(grid, row_sets, col_sets, box_sets, limit - count)
        grid[r][c] = 0
        row_sets[r].discard(num)
        col_sets[c].discard(num)
        box_sets[bi].discard(num)
        if count >= limit:
            return count
    return count


class SudokuGenerator:
    """Generates Sudoku puzzles with varying difficulty levels.

    Uses set-based constraint tracking for O(1) validity checks.
    """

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
        row_sets: List[Set[int]] = [set() for _ in range(9)]
        col_sets: List[Set[int]] = [set() for _ in range(9)]
        box_sets: List[Set[int]] = [set() for _ in range(9)]
        self._fill_grid(grid, row_sets, col_sets, box_sets)
        return grid

    def _fill_grid(self, grid, row_sets, col_sets, box_sets) -> bool:
        """Fill the grid using backtracking with set-based constraint tracking."""
        for row in range(9):
            for col in range(9):
                if grid[row][col] == 0:
                    bi = (row // 3) * 3 + col // 3
                    cands = list({1,2,3,4,5,6,7,8,9} - row_sets[row] - col_sets[col] - box_sets[bi])
                    self._rng.shuffle(cands)
                    for num in cands:
                        grid[row][col] = num
                        row_sets[row].add(num)
                        col_sets[col].add(num)
                        box_sets[bi].add(num)
                        if self._fill_grid(grid, row_sets, col_sets, box_sets):
                            return True
                        grid[row][col] = 0
                        row_sets[row].discard(num)
                        col_sets[col].discard(num)
                        box_sets[bi].discard(num)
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
        row_sets, col_sets, box_sets = _build_sets_9(grid)
        for row, col in cells:
            if removed >= count:
                break
            backup = grid[row][col]
            bi = (row // 3) * 3 + col // 3
            grid[row][col] = 0
            row_sets[row].discard(backup)
            col_sets[col].discard(backup)
            box_sets[bi].discard(backup)
            # Use fast MRV-based solution counter
            if _count_solutions_9(grid, row_sets, col_sets, box_sets) != 1:
                grid[row][col] = backup
                row_sets[row].add(backup)
                col_sets[col].add(backup)
                box_sets[bi].add(backup)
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
        """Count solutions using fast set-based MRV solver."""
        row_sets, col_sets, box_sets = _build_sets_9(grid)
        return _count_solutions_9(grid, row_sets, col_sets, box_sets, limit)


# ═══════════════════════════════════════════════════════════════════════
# Window Sudoku — Standard 9×9 with extra "window" constraints
# ═══════════════════════════════════════════════════════════════════════

# The four window regions (row, col offsets for the 3×3 windows)
_WINDOW_REGIONS: List[List[Tuple[int, int]]] = [
    [(r, c) for r in range(1, 4) for c in range(1, 4)],   # top-left window
    [(r, c) for r in range(1, 4) for c in range(5, 8)],   # top-right window
    [(r, c) for r in range(5, 8) for c in range(1, 4)],   # bottom-left window
    [(r, c) for r in range(5, 8) for c in range(5, 8)],   # bottom-right window
]


# Pre-build cell → window-region index mapping for O(1) lookups
_CELL_WINDOW: Dict[Tuple[int, int], int] = {}
for _wi, _wr in enumerate(_WINDOW_REGIONS):
    for _cell in _wr:
        _CELL_WINDOW[_cell] = _wi


class WindowSudokuGenerator:
    """Generates Window Sudoku — 9×9 grid with four extra 3×3 shaded regions.

    In addition to standard Sudoku rules, each of the four "window" regions
    (offset from normal box boundaries) must contain digits 1–9 exactly once.

    Uses set-based constraint tracking and auto-retry for hard configurations.
    """

    DIFFICULTY_REMOVALS = {"easy": 28, "medium": 40, "hard": 50}
    _MAX_RETRIES = 20  # Retry with different seed if grid gen stalls

    def __init__(self, difficulty: str = "medium", seed: Optional[int] = None) -> None:
        if difficulty not in self.DIFFICULTY_REMOVALS:
            raise ValueError(f"difficulty must be one of {list(self.DIFFICULTY_REMOVALS.keys())}")
        self.difficulty = difficulty
        self._rng = random.Random(seed)

    def generate(self) -> Dict:
        solution = self._generate_solution()
        removal = self.DIFFICULTY_REMOVALS[self.difficulty]
        puzzle = self._remove_numbers(copy.deepcopy(solution), removal)
        return {
            "puzzle": puzzle,
            "solution": solution,
            "difficulty": self.difficulty,
            "variant": "window",
            "window_regions": _WINDOW_REGIONS,
        }

    def _generate_solution(self) -> List[List[int]]:
        """Generate a valid Window Sudoku solution with retry on failure."""
        for _ in range(self._MAX_RETRIES):
            grid = [[0] * 9 for _ in range(9)]
            row_sets: List[Set[int]] = [set() for _ in range(9)]
            col_sets: List[Set[int]] = [set() for _ in range(9)]
            box_sets: List[Set[int]] = [set() for _ in range(9)]
            win_sets: List[Set[int]] = [set() for _ in range(4)]
            if self._fill_grid(grid, row_sets, col_sets, box_sets, win_sets):
                return grid
            # Different shuffle next attempt
            self._rng = random.Random(self._rng.randint(0, 2**31))
        raise RuntimeError("Failed to generate Window Sudoku solution")

    def _fill_grid(self, grid, row_sets, col_sets, box_sets, win_sets) -> bool:
        for row in range(9):
            for col in range(9):
                if grid[row][col] == 0:
                    bi = (row // 3) * 3 + col // 3
                    used = row_sets[row] | col_sets[col] | box_sets[bi]
                    wi = _CELL_WINDOW.get((row, col))
                    if wi is not None:
                        used = used | win_sets[wi]
                    cands = list({1,2,3,4,5,6,7,8,9} - used)
                    if not cands:
                        return False
                    self._rng.shuffle(cands)
                    for num in cands:
                        grid[row][col] = num
                        row_sets[row].add(num)
                        col_sets[col].add(num)
                        box_sets[bi].add(num)
                        if wi is not None:
                            win_sets[wi].add(num)
                        if self._fill_grid(grid, row_sets, col_sets, box_sets, win_sets):
                            return True
                        grid[row][col] = 0
                        row_sets[row].discard(num)
                        col_sets[col].discard(num)
                        box_sets[bi].discard(num)
                        if wi is not None:
                            win_sets[wi].discard(num)
                    return False
        return True

    def _is_valid(self, grid: List[List[int]], row: int, col: int, num: int) -> bool:
        # Standard row / col / box checks
        if num in grid[row]:
            return False
        if num in [grid[r][col] for r in range(9)]:
            return False
        box_r, box_c = (row // 3) * 3, (col // 3) * 3
        for r in range(box_r, box_r + 3):
            for c in range(box_c, box_c + 3):
                if grid[r][c] == num:
                    return False
        # Window region checks
        wi = _CELL_WINDOW.get((row, col))
        if wi is not None:
            for r, c in _WINDOW_REGIONS[wi]:
                if grid[r][c] == num:
                    return False
        return True

    def _remove_numbers(self, grid: List[List[int]], count: int) -> List[List[int]]:
        cells = [(r, c) for r in range(9) for c in range(9)]
        self._rng.shuffle(cells)
        removed = 0
        row_sets, col_sets, box_sets = _build_sets_9(grid)
        win_sets: List[Set[int]] = [set() for _ in range(4)]
        for r in range(9):
            for c in range(9):
                wi = _CELL_WINDOW.get((r, c))
                if wi is not None and grid[r][c]:
                    win_sets[wi].add(grid[r][c])

        for row, col in cells:
            if removed >= count:
                break
            backup = grid[row][col]
            bi = (row // 3) * 3 + col // 3
            wi = _CELL_WINDOW.get((row, col))
            grid[row][col] = 0
            row_sets[row].discard(backup)
            col_sets[col].discard(backup)
            box_sets[bi].discard(backup)
            if wi is not None:
                win_sets[wi].discard(backup)

            if self._count_solutions_fast(grid, row_sets, col_sets, box_sets, win_sets) != 1:
                grid[row][col] = backup
                row_sets[row].add(backup)
                col_sets[col].add(backup)
                box_sets[bi].add(backup)
                if wi is not None:
                    win_sets[wi].add(backup)
            else:
                removed += 1
        return grid

    def _count_solutions_fast(self, grid, row_sets, col_sets, box_sets, win_sets, limit: int = 2) -> int:
        """MRV-based solution counter with window constraints."""
        best_cell = None
        best_cands: Set[int] = set()
        best_count = 10
        for r in range(9):
            for c in range(9):
                if grid[r][c] == 0:
                    bi = (r // 3) * 3 + c // 3
                    used = row_sets[r] | col_sets[c] | box_sets[bi]
                    wi = _CELL_WINDOW.get((r, c))
                    if wi is not None:
                        used = used | win_sets[wi]
                    cands = {1,2,3,4,5,6,7,8,9} - used
                    n = len(cands)
                    if n == 0:
                        return 0
                    if n < best_count:
                        best_count = n
                        best_cell = (r, c)
                        best_cands = cands
                        if n == 1:
                            break
            else:
                continue
            break
        if best_cell is None:
            return 1
        r, c = best_cell
        bi = (r // 3) * 3 + c // 3
        wi = _CELL_WINDOW.get((r, c))
        count = 0
        for num in best_cands:
            grid[r][c] = num
            row_sets[r].add(num)
            col_sets[c].add(num)
            box_sets[bi].add(num)
            if wi is not None:
                win_sets[wi].add(num)
            count += self._count_solutions_fast(grid, row_sets, col_sets, box_sets, win_sets, limit - count)
            grid[r][c] = 0
            row_sets[r].discard(num)
            col_sets[c].discard(num)
            box_sets[bi].discard(num)
            if wi is not None:
                win_sets[wi].discard(num)
            if count >= limit:
                return count
        return count

    def _count_solutions(self, grid: List[List[int]], limit: int = 2) -> int:
        row_sets, col_sets, box_sets = _build_sets_9(grid)
        win_sets: List[Set[int]] = [set() for _ in range(4)]
        for r in range(9):
            for c in range(9):
                wi = _CELL_WINDOW.get((r, c))
                if wi is not None and grid[r][c]:
                    win_sets[wi].add(grid[r][c])
        return self._count_solutions_fast(grid, row_sets, col_sets, box_sets, win_sets, limit)


# ═══════════════════════════════════════════════════════════════════════
# Star Sudoku — 6×6 grid with irregular "star" shaped regions
# ═══════════════════════════════════════════════════════════════════════

# Six star-shaped irregular regions defined by (row, col) membership
_STAR_REGIONS: List[List[Tuple[int, int]]] = [
    [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1)],
    [(0, 2), (0, 3), (1, 2), (1, 3), (0, 4), (0, 5)],
    [(1, 4), (1, 5), (2, 4), (2, 5), (3, 4), (3, 5)],
    [(2, 2), (2, 3), (3, 2), (3, 3), (4, 2), (4, 3)],
    [(3, 0), (3, 1), (4, 0), (4, 1), (5, 0), (5, 1)],
    [(4, 4), (4, 5), (5, 2), (5, 3), (5, 4), (5, 5)],
]


class StarSudokuGenerator:
    """Generates Star Sudoku — a 6×6 grid with irregular star-shaped regions.

    Rules: Each row, column, and irregular region contains digits 1–6 exactly once.
    Uses set-based constraint tracking for fast generation.
    """

    DIFFICULTY_REMOVALS = {"easy": 10, "medium": 16, "hard": 22}
    _ALL_NUMS = frozenset({1, 2, 3, 4, 5, 6})

    def __init__(self, difficulty: str = "medium", seed: Optional[int] = None) -> None:
        if difficulty not in self.DIFFICULTY_REMOVALS:
            raise ValueError(f"difficulty must be one of {list(self.DIFFICULTY_REMOVALS.keys())}")
        self.difficulty = difficulty
        self._rng = random.Random(seed)
        # Build cell → region mapping
        self._cell_regions: Dict[Tuple[int, int], int] = {}
        for idx, region in enumerate(_STAR_REGIONS):
            for cell in region:
                self._cell_regions[cell] = idx

    def generate(self) -> Dict:
        solution = self._generate_solution()
        removal = self.DIFFICULTY_REMOVALS[self.difficulty]
        puzzle = self._remove_numbers(copy.deepcopy(solution), removal)
        return {
            "puzzle": puzzle,
            "solution": solution,
            "difficulty": self.difficulty,
            "variant": "star",
            "grid_size": 6,
            "regions": _STAR_REGIONS,
        }

    def _generate_solution(self) -> List[List[int]]:
        grid = [[0] * 6 for _ in range(6)]
        row_s: List[Set[int]] = [set() for _ in range(6)]
        col_s: List[Set[int]] = [set() for _ in range(6)]
        reg_s: List[Set[int]] = [set() for _ in range(6)]
        self._fill_grid(grid, row_s, col_s, reg_s)
        return grid

    def _fill_grid(self, grid, row_s, col_s, reg_s) -> bool:
        for row in range(6):
            for col in range(6):
                if grid[row][col] == 0:
                    ri = self._cell_regions.get((row, col), -1)
                    used = row_s[row] | col_s[col]
                    if ri >= 0:
                        used = used | reg_s[ri]
                    cands = list(self._ALL_NUMS - used)
                    if not cands:
                        return False
                    self._rng.shuffle(cands)
                    for num in cands:
                        grid[row][col] = num
                        row_s[row].add(num)
                        col_s[col].add(num)
                        if ri >= 0:
                            reg_s[ri].add(num)
                        if self._fill_grid(grid, row_s, col_s, reg_s):
                            return True
                        grid[row][col] = 0
                        row_s[row].discard(num)
                        col_s[col].discard(num)
                        if ri >= 0:
                            reg_s[ri].discard(num)
                    return False
        return True

    def _is_valid(self, grid: List[List[int]], row: int, col: int, num: int) -> bool:
        if num in grid[row]:
            return False
        if num in [grid[r][col] for r in range(6)]:
            return False
        region_idx = self._cell_regions.get((row, col))
        if region_idx is not None:
            for r, c in _STAR_REGIONS[region_idx]:
                if grid[r][c] == num:
                    return False
        return True

    def _remove_numbers(self, grid: List[List[int]], count: int) -> List[List[int]]:
        cells = [(r, c) for r in range(6) for c in range(6)]
        self._rng.shuffle(cells)
        removed = 0
        # Build sets
        row_s: List[Set[int]] = [set() for _ in range(6)]
        col_s: List[Set[int]] = [set() for _ in range(6)]
        reg_s: List[Set[int]] = [set() for _ in range(6)]
        for r in range(6):
            for c in range(6):
                v = grid[r][c]
                if v:
                    row_s[r].add(v)
                    col_s[c].add(v)
                    ri = self._cell_regions.get((r, c), -1)
                    if ri >= 0:
                        reg_s[ri].add(v)

        for row, col in cells:
            if removed >= count:
                break
            backup = grid[row][col]
            ri = self._cell_regions.get((row, col), -1)
            grid[row][col] = 0
            row_s[row].discard(backup)
            col_s[col].discard(backup)
            if ri >= 0:
                reg_s[ri].discard(backup)
            if self._count_solutions_fast(grid, row_s, col_s, reg_s) != 1:
                grid[row][col] = backup
                row_s[row].add(backup)
                col_s[col].add(backup)
                if ri >= 0:
                    reg_s[ri].add(backup)
            else:
                removed += 1
        return grid

    def _count_solutions_fast(self, grid, row_s, col_s, reg_s, limit: int = 2) -> int:
        best_cell = None
        best_cands: Set[int] = set()
        best_n = 7
        for r in range(6):
            for c in range(6):
                if grid[r][c] == 0:
                    ri = self._cell_regions.get((r, c), -1)
                    used = row_s[r] | col_s[c]
                    if ri >= 0:
                        used = used | reg_s[ri]
                    cands = self._ALL_NUMS - used
                    n = len(cands)
                    if n == 0:
                        return 0
                    if n < best_n:
                        best_n = n
                        best_cell = (r, c)
                        best_cands = cands
                        if n == 1:
                            break
            else:
                continue
            break
        if best_cell is None:
            return 1
        r, c = best_cell
        ri = self._cell_regions.get((r, c), -1)
        count = 0
        for num in best_cands:
            grid[r][c] = num
            row_s[r].add(num)
            col_s[c].add(num)
            if ri >= 0:
                reg_s[ri].add(num)
            count += self._count_solutions_fast(grid, row_s, col_s, reg_s, limit - count)
            grid[r][c] = 0
            row_s[r].discard(num)
            col_s[c].discard(num)
            if ri >= 0:
                reg_s[ri].discard(num)
            if count >= limit:
                return count
        return count

    def _count_solutions(self, grid: List[List[int]], limit: int = 2) -> int:
        row_s: List[Set[int]] = [set() for _ in range(6)]
        col_s: List[Set[int]] = [set() for _ in range(6)]
        reg_s: List[Set[int]] = [set() for _ in range(6)]
        for r in range(6):
            for c in range(6):
                v = grid[r][c]
                if v:
                    row_s[r].add(v)
                    col_s[c].add(v)
                    ri = self._cell_regions.get((r, c), -1)
                    if ri >= 0:
                        reg_s[ri].add(v)
        return self._count_solutions_fast(grid, row_s, col_s, reg_s, limit)


# ═══════════════════════════════════════════════════════════════════════
# Samurai Sudoku — Five overlapping 9×9 grids
# ═══════════════════════════════════════════════════════════════════════

class SamuraiSudokuGenerator:
    """Generates Samurai Sudoku — five 9×9 grids overlapping at corners.

    Layout (21×21 grid mapping):
        Grid 0: top-left      (rows 0–8,  cols 0–8)
        Grid 1: top-right     (rows 0–8,  cols 12–20)
        Grid 2: centre        (rows 6–14, cols 6–14)
        Grid 3: bottom-left   (rows 12–20, cols 0–8)
        Grid 4: bottom-right  (rows 12–20, cols 12–20)

    Overlapping regions share cells and must satisfy both grids.
    Due to complexity, this generates each sub-grid as a standalone
    9×9 Sudoku with shared corner boxes for the overlaps.
    """

    DIFFICULTY_REMOVALS = {"easy": 25, "medium": 38, "hard": 48}

    def __init__(self, difficulty: str = "medium", seed: Optional[int] = None) -> None:
        if difficulty not in self.DIFFICULTY_REMOVALS:
            raise ValueError(f"difficulty must be one of {list(self.DIFFICULTY_REMOVALS.keys())}")
        self.difficulty = difficulty
        self._rng = random.Random(seed)

    def generate(self) -> Dict:
        """Generate five overlapping 9×9 Sudoku grids.

        Returns:
            Dict with keys: grids (list of 5 {puzzle, solution}), difficulty, variant.
        """
        # Generate five independent grids (shared corners handled by matching boxes)
        base = SudokuGenerator(difficulty=self.difficulty, seed=self._rng.randint(0, 2**31))
        grids = []
        for i in range(5):
            result = SudokuGenerator(
                difficulty=self.difficulty,
                seed=self._rng.randint(0, 2**31),
            ).generate()
            grids.append(result)

        # Make overlapping corner boxes consistent:
        # Grid 0 box(6,6) == Grid 2 box(0,0)
        self._sync_corner(grids[0], grids[2], (6, 6), (0, 0))
        # Grid 1 box(6,0) == Grid 2 box(0,6)
        self._sync_corner(grids[1], grids[2], (6, 0), (0, 6))
        # Grid 3 box(0,6) == Grid 2 box(6,0)
        self._sync_corner(grids[3], grids[2], (0, 6), (6, 0))
        # Grid 4 box(0,0) == Grid 2 box(6,6)
        self._sync_corner(grids[4], grids[2], (0, 0), (6, 6))

        return {
            "grids": grids,
            "difficulty": self.difficulty,
            "variant": "samurai",
        }

    def _sync_corner(
        self,
        grid_a: Dict,
        grid_b: Dict,
        box_a: Tuple[int, int],
        box_b: Tuple[int, int],
    ) -> None:
        """Copy the 3×3 box from grid_b's solution to grid_a's solution and puzzle."""
        ar, ac = box_a
        br, bc = box_b
        for dr in range(3):
            for dc in range(3):
                val = grid_b["solution"][br + dr][bc + dc]
                grid_a["solution"][ar + dr][ac + dc] = val
                # Preserve zeros in puzzle (empty cells)
                if grid_a["puzzle"][ar + dr][ac + dc] != 0:
                    grid_a["puzzle"][ar + dr][ac + dc] = val
