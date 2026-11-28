"""Playfield grid, collision detection, ghost projection, and row clearing."""

from __future__ import annotations

from .constants import BOARD_WIDTH, TOTAL_HEIGHT
from .pieces import Piece


class Board:
    """10x24 Tetris playfield (top 4 rows hidden buffer, bottom 20 visible)."""

    def __init__(self, width: int = BOARD_WIDTH, height: int = TOTAL_HEIGHT) -> None:
        self.width = width
        self.height = height
        self.grid: list[list[str | None]] = [
            [None for _ in range(width)] for _ in range(height)
        ]

    def reset(self) -> None:
        for row in self.grid:
            for col in range(self.width):
                row[col] = None

    def is_blocked(self, x: int, y: int) -> bool:
        """Return True if (x, y) is outside playfield bounds or occupied."""
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return True
        return self.grid[y][x] is not None

    def is_valid(
        self,
        piece: Piece,
        dx: int = 0,
        dy: int = 0,
        rotation: int | None = None,
    ) -> bool:
        """Return True if placing `piece` with offset/rotation has no collisions."""
        for x, y in piece.cells(dx=dx, dy=dy, rotation=rotation):
            if x < 0 or x >= self.width or y >= self.height:
                return False
            if y >= 0 and self.grid[y][x] is not None:
                return False
        return True

    def touches_locked_piece(self, piece: Piece) -> bool:
        """Return True if any mino of `piece` is orthogonally adjacent to a locked piece."""
        for x, y in piece.cells():
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx = x + dx
                ny = y + dy
                if 0 <= nx < self.width and 0 <= ny < self.height:
                    if self.grid[ny][nx] is not None:
                        return True
        return False

    def ghost_y(self, piece: Piece) -> int:
        """Return the lowest valid y-coordinate for `piece`."""
        dy = 0
        while self.is_valid(piece, dy=dy + 1):
            dy += 1
        return piece.y + dy

    def lock_piece(self, piece: Piece) -> None:
        """Write `piece`'s minos permanently into the board grid."""
        for x, y in piece.cells():
            if 0 <= y < self.height and 0 <= x < self.width:
                self.grid[y][x] = piece.kind

    def find_full_rows(self) -> list[int]:
        """Return sorted row indices that are completely filled."""
        return [
            r for r in range(self.height)
            if all(cell is not None for cell in self.grid[r])
        ]

    def clear_rows(self, rows: list[int]) -> int:
        """Remove specified row indices and insert empty rows at the top."""
        if not rows:
            return 0
        row_set = set(rows)
        remaining = [self.grid[r] for r in range(self.height) if r not in row_set]
        cleared = self.height - len(remaining)
        new_top = [[None for _ in range(self.width)] for _ in range(cleared)]
        self.grid = new_top + remaining
        return cleared

    def is_empty(self) -> bool:
        """Return True if every cell on the board is empty (Perfect Clear)."""
        return all(cell is None for row in self.grid for cell in row)
