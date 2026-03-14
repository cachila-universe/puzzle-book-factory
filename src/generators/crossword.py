"""Crossword puzzle generator."""

import random
from typing import Dict, List, Optional, Tuple


EMPTY = "."
BLACK = "#"


class CrosswordGenerator:
    """Generates crossword-style puzzles by interlocking words on a grid."""

    def __init__(self, grid_size: int = 15, seed: Optional[int] = None) -> None:
        if grid_size < 5:
            raise ValueError("grid_size must be at least 5")
        self.grid_size = grid_size
        self._rng = random.Random(seed)
        self._grid: List[List[str]] = []
        self._solution: List[List[str]] = []
        self._placements: List[Dict] = []  # {word, row, col, direction, number}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(
        self,
        words: List[str],
        clues: Optional[Dict[str, str]] = None,
    ) -> Dict:
        """Place words in crossword format and return the puzzle data.

        Args:
            words: Words to include in the crossword.
            clues: Optional dict mapping word -> clue string.

        Returns:
            Dict with keys: grid, across_clues, down_clues, solution.
        """
        if not words:
            raise ValueError("At least one word must be provided")

        cleaned = [w.upper().strip() for w in words if len(w.strip()) >= 2]
        cleaned = [w for w in cleaned if len(w) <= self.grid_size]
        if not cleaned:
            raise ValueError("No valid words after filtering")

        self._grid = [[EMPTY] * self.grid_size for _ in range(self.grid_size)]
        self._solution = [[EMPTY] * self.grid_size for _ in range(self.grid_size)]
        self._placements = []

        sorted_words = sorted(set(cleaned), key=len, reverse=True)
        self._place_words(sorted_words)

        self._fill_black_squares()
        clue_numbers = self._assign_numbers()

        across_clues: Dict[int, Tuple[str, str]] = {}
        down_clues: Dict[int, Tuple[str, str]] = {}

        for placement in self._placements:
            num = placement.get("number")
            if num is None:
                continue
            word = placement["word"]
            clue_text = (clues or {}).get(word, f"Clue for {word.title()}")
            if placement["direction"] == "across":
                across_clues[num] = (word, clue_text)
            else:
                down_clues[num] = (word, clue_text)

        blank_grid = [
            [EMPTY if cell == EMPTY else "" for cell in row]
            for row in self._grid
        ]
        # Replace EMPTY squares that have no letter with BLACK
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if self._grid[r][c] == EMPTY:
                    blank_grid[r][c] = BLACK

        return {
            "grid": blank_grid,
            "across_clues": across_clues,
            "down_clues": down_clues,
            "solution": [row[:] for row in self._solution],
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _place_words(self, words: List[str]) -> None:
        """Place words onto the grid, interlocking where possible."""
        if not words:
            return

        # Place first word horizontally in the center
        first = words[0]
        start_col = max(0, (self.grid_size - len(first)) // 2)
        start_row = self.grid_size // 2
        self._commit_word(first, start_row, start_col, "across")

        for word in words[1:]:
            placed = False
            self._rng.shuffle(self._placements)  # vary intersection attempts
            for existing in list(self._placements):
                intersections = self._find_intersections(word, existing["word"])
                self._rng.shuffle(intersections)
                for w_idx, e_idx in intersections:
                    if existing["direction"] == "across":
                        row = existing["row"] - w_idx
                        col = existing["col"] + e_idx
                        direction = "down"
                    else:
                        row = existing["row"] + e_idx
                        col = existing["col"] - w_idx
                        direction = "across"
                    if self._can_place(word, row, col, direction):
                        self._commit_word(word, row, col, direction)
                        placed = True
                        break
                if placed:
                    break

            if not placed:
                # Try placing freely without intersection
                self._place_free(word)

    def _find_intersections(
        self, word1: str, word2: str
    ) -> List[Tuple[int, int]]:
        """Return list of (idx_in_word1, idx_in_word2) where letters match."""
        intersections = []
        for i, ch1 in enumerate(word1):
            for j, ch2 in enumerate(word2):
                if ch1 == ch2:
                    intersections.append((i, j))
        return intersections

    def _can_place(
        self, word: str, row: int, col: int, direction: str
    ) -> bool:
        """Return True if word can be placed without conflict."""
        if direction == "across":
            if col < 0 or col + len(word) > self.grid_size:
                return False
            if row < 0 or row >= self.grid_size:
                return False
            # Check cells before and after
            if col > 0 and self._solution[row][col - 1] != EMPTY:
                return False
            if col + len(word) < self.grid_size and self._solution[row][col + len(word)] != EMPTY:
                return False
            for i, letter in enumerate(word):
                c = col + i
                existing = self._solution[row][c]
                if existing != EMPTY and existing != letter:
                    return False
                # Neighbour check above/below (only when cell will be new)
                if existing == EMPTY:
                    if row > 0 and self._solution[row - 1][c] != EMPTY:
                        return False
                    if row < self.grid_size - 1 and self._solution[row + 1][c] != EMPTY:
                        return False
        else:  # down
            if row < 0 or row + len(word) > self.grid_size:
                return False
            if col < 0 or col >= self.grid_size:
                return False
            if row > 0 and self._solution[row - 1][col] != EMPTY:
                return False
            if row + len(word) < self.grid_size and self._solution[row + len(word)][col] != EMPTY:
                return False
            for i, letter in enumerate(word):
                r = row + i
                existing = self._solution[r][col]
                if existing != EMPTY and existing != letter:
                    return False
                if existing == EMPTY:
                    if col > 0 and self._solution[r][col - 1] != EMPTY:
                        return False
                    if col < self.grid_size - 1 and self._solution[r][col + 1] != EMPTY:
                        return False
        return True

    def _commit_word(
        self, word: str, row: int, col: int, direction: str
    ) -> None:
        """Write the word into the solution and grid."""
        for i, letter in enumerate(word):
            if direction == "across":
                self._solution[row][col + i] = letter
                self._grid[row][col + i] = letter
            else:
                self._solution[row + i][col] = letter
                self._grid[row + i][col] = letter
        self._placements.append(
            {"word": word, "row": row, "col": col, "direction": direction, "number": None}
        )

    def _place_free(self, word: str) -> None:
        """Attempt to place a word anywhere on the grid without intersection."""
        for _ in range(100):
            direction = self._rng.choice(["across", "down"])
            if direction == "across":
                row = self._rng.randint(0, self.grid_size - 1)
                col = self._rng.randint(0, self.grid_size - len(word))
            else:
                row = self._rng.randint(0, self.grid_size - len(word))
                col = self._rng.randint(0, self.grid_size - 1)
            if self._can_place(word, row, col, direction):
                self._commit_word(word, row, col, direction)
                return

    def _fill_black_squares(self) -> None:
        """Mark unfilled cells as black in the display grid."""
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                if self._grid[r][c] == EMPTY:
                    self._grid[r][c] = BLACK

    def _assign_numbers(self) -> Dict[int, Tuple[int, int]]:
        """Assign clue numbers to word-starting cells; return {num: (row,col)}."""
        numberable: List[Tuple[int, int, str]] = []
        for placement in self._placements:
            r, c = placement["row"], placement["col"]
            numberable.append((r, c, placement["direction"]))

        # Assign numbers in reading order (top-to-bottom, left-to-right)
        seen: Dict[Tuple[int, int], int] = {}
        counter = 1
        sorted_positions = sorted(set((r, c) for r, c, _ in numberable))
        for r, c in sorted_positions:
            if (r, c) not in seen:
                seen[(r, c)] = counter
                counter += 1

        for placement in self._placements:
            key = (placement["row"], placement["col"])
            placement["number"] = seen.get(key)

        return {v: k for k, v in seen.items()}
