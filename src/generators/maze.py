"""Maze generator using depth-first search with BFS solver."""

import random
from collections import deque
from typing import Dict, List, Optional, Tuple


class MazeGenerator:
    """Generates mazes using randomized DFS and solves them with BFS."""

    def __init__(self, size: int = 20, seed: Optional[int] = None) -> None:
        if size < 5:
            raise ValueError("size must be at least 5")
        self.size = size
        self._rng = random.Random(seed)
        # Internal cell grid (size x size logical cells)
        # Rendered to (2*size+1) x (2*size+1) wall grid
        self._wall_size = 2 * size + 1
        self._grid: List[List[int]] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self) -> Dict:
        """Generate a maze and its solution path.

        Returns:
            Dict with keys: grid, solution_path, entrance, exit, size.
        """
        self._grid = [[1] * self._wall_size for _ in range(self._wall_size)]
        self._generate_dfs()

        entrance = (1, 0)
        exit_cell = (self._wall_size - 2, self._wall_size - 1)

        # Open entrance and exit
        self._grid[entrance[0]][entrance[1]] = 0
        self._grid[exit_cell[0]][exit_cell[1]] = 0

        solution = self._solve_maze(entrance, exit_cell)

        return {
            "grid": [row[:] for row in self._grid],
            "solution_path": solution,
            "entrance": entrance,
            "exit": exit_cell,
            "size": self.size,
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _cell_to_grid(self, row: int, col: int) -> Tuple[int, int]:
        """Convert logical cell (row, col) to wall-grid coordinates."""
        return (row * 2 + 1, col * 2 + 1)

    def _generate_dfs(self) -> None:
        """Carve passages using iterative randomized DFS."""
        start_row, start_col = 0, 0
        gr, gc = self._cell_to_grid(start_row, start_col)
        self._grid[gr][gc] = 0

        stack = [(start_row, start_col)]
        visited = {(start_row, start_col)}

        while stack:
            row, col = stack[-1]
            neighbours = self._unvisited_neighbours(row, col, visited)
            if neighbours:
                nr, nc = self._rng.choice(neighbours)
                # Carve wall between current and neighbour
                wall_r = row * 2 + 1 + (nr - row)
                wall_c = col * 2 + 1 + (nc - col)
                self._grid[wall_r][wall_c] = 0
                ngr, ngc = self._cell_to_grid(nr, nc)
                self._grid[ngr][ngc] = 0
                visited.add((nr, nc))
                stack.append((nr, nc))
            else:
                stack.pop()

    def _unvisited_neighbours(
        self, row: int, col: int, visited: set
    ) -> List[Tuple[int, int]]:
        """Return unvisited logical neighbours of cell (row, col)."""
        neighbours = []
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = row + dr, col + dc
            if 0 <= nr < self.size and 0 <= nc < self.size:
                if (nr, nc) not in visited:
                    neighbours.append((nr, nc))
        return neighbours

    def _solve_maze(
        self,
        entrance: Tuple[int, int],
        exit_cell: Tuple[int, int],
    ) -> List[Tuple[int, int]]:
        """Find the solution path from entrance to exit using BFS."""
        parent: Dict[Tuple[int, int], Tuple[int, int] | None] = {entrance: None}
        queue: deque = deque([entrance])
        ws = self._wall_size
        grid = self._grid

        while queue:
            cell = queue.popleft()
            if cell == exit_cell:
                # Reconstruct path
                path: List[Tuple[int, int]] = []
                cur: Tuple[int, int] | None = cell
                while cur is not None:
                    path.append(cur)
                    cur = parent[cur]
                path.reverse()
                return path
            r, c = cell
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, c + dc
                if (
                    0 <= nr < ws
                    and 0 <= nc < ws
                    and grid[nr][nc] == 0
                    and (nr, nc) not in parent
                ):
                    parent[(nr, nc)] = cell
                    queue.append((nr, nc))
        return []
