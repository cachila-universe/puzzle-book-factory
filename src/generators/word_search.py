"""Word Search puzzle generator."""

import random
from typing import Dict, List, Optional, Tuple


DIRECTIONS = {
    "horizontal": (0, 1),
    "vertical": (1, 0),
    "diagonal": (1, 1),
    "reverse_horizontal": (0, -1),
    "reverse_vertical": (-1, 0),
    "reverse_diagonal": (-1, -1),
    "diagonal_up": (-1, 1),
    "diagonal_down_left": (1, -1),
}


class WordSearchGenerator:
    """Generates word search puzzles with configurable grid size and directions."""

    def __init__(
        self,
        grid_size: int = 15,
        directions: Optional[List[str]] = None,
        seed: Optional[int] = None,
    ) -> None:
        if grid_size < 5:
            raise ValueError("grid_size must be at least 5")
        self.grid_size = grid_size
        self.directions = directions or list(DIRECTIONS.keys())
        self._rng = random.Random(seed)
        self._grid: List[List[str]] = []
        self._placed: Dict[str, List[Tuple[int, int]]] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, words: List[str]) -> Dict:
        """Place words in the grid and fill remaining cells with random letters.

        Args:
            words: List of words to place in the puzzle.

        Returns:
            Dict with keys: grid, words, answer_key.

        Raises:
            ValueError: If no words can be placed.
        """
        if not words:
            raise ValueError("At least one word must be provided")

        cleaned = [w.upper().strip() for w in words if w.strip()]
        too_long = [w for w in cleaned if len(w) > self.grid_size]
        if too_long:
            # Drop words that are too long rather than raising
            cleaned = [w for w in cleaned if len(w) <= self.grid_size]
        if not cleaned:
            raise ValueError(
                f"All words are too long for a {self.grid_size}x{self.grid_size} grid"
            )

        self._grid = [["" for _ in range(self.grid_size)] for _ in range(self.grid_size)]
        self._placed = {}

        # Sort by length descending for better placement
        words_to_place = sorted(cleaned, key=len, reverse=True)

        for word in words_to_place:
            self._try_place_word(word)

        if not self._placed:
            raise ValueError("Could not place any words in the grid")

        self._fill_empty()

        return {
            "grid": [row[:] for row in self._grid],
            "words": list(self._placed.keys()),
            "answer_key": {w: list(coords) for w, coords in self._placed.items()},
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _try_place_word(self, word: str, max_attempts: int = 200) -> bool:
        """Attempt to place a word; return True on success."""
        dir_keys = self.directions[:]
        for _ in range(max_attempts):
            direction = self._rng.choice(dir_keys)
            placed = self._place_word(word, direction)
            if placed is not None:
                self._placed[word] = placed
                return True
        return False

    def _place_word(
        self, word: str, direction: str
    ) -> Optional[List[Tuple[int, int]]]:
        """Try a single placement attempt; return coords or None."""
        dr, dc = DIRECTIONS[direction]
        length = len(word)

        # Compute valid starting ranges
        if dr == 0:
            rows = list(range(self.grid_size))
        elif dr > 0:
            rows = list(range(self.grid_size - length + 1))
        else:
            rows = list(range(length - 1, self.grid_size))

        if dc == 0:
            cols = list(range(self.grid_size))
        elif dc > 0:
            cols = list(range(self.grid_size - length + 1))
        else:
            cols = list(range(length - 1, self.grid_size))

        if not rows or not cols:
            return None

        row = self._rng.choice(rows)
        col = self._rng.choice(cols)

        coords: List[Tuple[int, int]] = []
        for i, letter in enumerate(word):
            r = row + i * dr
            c = col + i * dc
            existing = self._grid[r][c]
            if existing != "" and existing != letter:
                return None
            coords.append((r, c))

        # Commit placement
        for (r, c), letter in zip(coords, word):
            self._grid[r][c] = letter

        return coords

    def _fill_empty(self) -> None:
        """Fill all empty grid cells with random uppercase letters."""
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if self._grid[r][c] == "":
                    self._grid[r][c] = self._rng.choice(alphabet)

    def _get_answer_key(self) -> Dict[str, List[Tuple[int, int]]]:
        """Return the answer key mapping word -> list of (row, col) positions."""
        return {w: list(coords) for w, coords in self._placed.items()}
