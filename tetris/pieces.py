"""Tetromino pieces, Classic & 7-Bag randomizers, SRS wall kicks, and T-Spin detection."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .constants import (
    BUFFER_HEIGHT,
    I_KICKS,
    JLSTZ_KICKS,
    PIECE_KINDS,
    TETROMINO_SHAPES,
)

if TYPE_CHECKING:
    from .board import Board


@dataclass
class Piece:
    """Active falling tetromino."""

    kind: str
    rotation: int = 0
    x: int = 3
    y: int = BUFFER_HEIGHT
    last_action_was_rotation: bool = False
    last_kick_index: int = 0

    def cells(
        self,
        dx: int = 0,
        dy: int = 0,
        rotation: int | None = None,
    ) -> tuple[tuple[int, int], ...]:
        """Return absolute board (col, row) coordinates of the piece's 4 minos."""
        rot = self.rotation if rotation is None else rotation % 4
        ox = self.x + dx
        oy = self.y + dy
        return tuple((ox + cx, oy + cy) for cx, cy in TETROMINO_SHAPES[self.kind][rot])

    def clone(self) -> Piece:
        return Piece(
            kind=self.kind,
            rotation=self.rotation,
            x=self.x,
            y=self.y,
            last_action_was_rotation=self.last_action_was_rotation,
            last_kick_index=self.last_kick_index,
        )


def spawn_piece(kind: str) -> Piece:
    """Create a piece at its canonical spawn position at the top of the visible well."""
    # I-piece flat row sits at offset y+1, so spawning at BUFFER_HEIGHT - 1 puts it on top visible row.
    y = BUFFER_HEIGHT - 1 if kind == "I" else BUFFER_HEIGHT
    return Piece(kind=kind, rotation=0, x=3, y=y)


class PieceRandomizer:
    """Base queue-backed randomizer interface."""

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)
        self._queue: list[str] = []

    def _refill(self) -> None:
        raise NotImplementedError

    def _ensure(self, count: int) -> None:
        while len(self._queue) < count:
            self._refill()

    def next_piece(self) -> str:
        self._ensure(1)
        return self._queue.pop(0)

    def peek(self, count: int) -> list[str]:
        self._ensure(count)
        return list(self._queue[:count])


class SevenBagRandomizer(PieceRandomizer):
    """Modern Guideline 7-bag randomizer."""

    def _refill(self) -> None:
        bag = list(PIECE_KINDS)
        self._rng.shuffle(bag)
        self._queue.extend(bag)


class ClassicRandomizer(PieceRandomizer):
    """Authentic NES-style 1-reroll randomizer.

    Rolls uniformly from 7 pieces (plus an 8th dummy slot on NES); if it matches
    the previous piece, rerolls once uniformly from the 7 pieces.
    """

    def __init__(self, seed: int | None = None) -> None:
        super().__init__(seed=seed)
        self._last: str | None = None

    def _refill(self) -> None:
        pick = self._rng.choice(PIECE_KINDS)
        if pick == self._last:
            pick = self._rng.choice(PIECE_KINDS)
        self._last = pick
        self._queue.append(pick)


def kick_offsets(kind: str, from_rot: int, to_rot: int, use_srs: bool) -> tuple[tuple[int, int], ...]:
    """Return candidate (dx, dy) kick offsets for a rotation."""
    if not use_srs or kind == "O":
        return ((0, 0),)
    table = I_KICKS if kind == "I" else JLSTZ_KICKS
    return table.get((from_rot % 4, to_rot % 4), ((0, 0),))


def try_rotate(piece: Piece, board: Board, delta: int, use_srs: bool) -> bool:
    """Attempt to rotate `piece` by `delta` steps (1=CW, -1=CCW, 2=180).

    Mutates `piece` in place on success and returns True; otherwise returns False.
    """
    from_rot = piece.rotation
    to_rot = (from_rot + delta) % 4
    offsets = kick_offsets(piece.kind, from_rot, to_rot, use_srs)

    for idx, (dx, dy) in enumerate(offsets):
        if board.is_valid(piece, dx=dx, dy=dy, rotation=to_rot):
            piece.x += dx
            piece.y += dy
            piece.rotation = to_rot
            piece.last_action_was_rotation = True
            piece.last_kick_index = idx
            return True
    return False


def detect_tspin(piece: Piece, board: Board) -> str | None:
    """Detect Modern Guideline T-Spin ('tspin', 'mini', or None) right before locking."""
    if piece.kind != "T" or not piece.last_action_was_rotation:
        return None

    # Center of the T piece in its 3x3 bounding box is (x+1, y+1).
    cx, cy = piece.x + 1, piece.y + 1
    corners = (
        (cx - 1, cy - 1),  # top-left
        (cx + 1, cy - 1),  # top-right
        (cx + 1, cy + 1),  # bottom-right
        (cx - 1, cy + 1),  # bottom-left
    )

    occupied = [board.is_blocked(x, y) for x, y in corners]
    if sum(occupied) < 3:
        return None

    # Front corners relative to T's facing direction (0=N, 1=E, 2=S, 3=W).
    front_indices = {
        0: (0, 1),
        1: (1, 2),
        2: (2, 3),
        3: (3, 0),
    }[piece.rotation % 4]

    both_front = occupied[front_indices[0]] and occupied[front_indices[1]]
    # Full T-Spin if both front corners are filled OR the 5th SRS kick (index 4) was used.
    if both_front or piece.last_kick_index == 4:
        return "tspin"
    return "mini"
