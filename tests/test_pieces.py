"""Tests for tetromino randomizers, Classic vs SRS rotation, and T-Spin detection."""

from __future__ import annotations

import unittest

from tetris.board import Board
from tetris.constants import PIECE_KINDS
from tetris.pieces import (
    ClassicRandomizer,
    Piece,
    SevenBagRandomizer,
    detect_tspin,
    try_rotate,
)


class TestRandomizers(unittest.TestCase):
    def test_seven_bag_yields_all_seven_per_bag(self) -> None:
        rng = SevenBagRandomizer(seed=42)
        for _ in range(5):
            bag = [rng.next_piece() for _ in range(7)]
            self.assertEqual(sorted(bag), sorted(PIECE_KINDS))

    def test_seven_bag_peek_does_not_consume(self) -> None:
        rng = SevenBagRandomizer(seed=7)
        preview = rng.peek(4)
        popped = [rng.next_piece() for _ in range(4)]
        self.assertEqual(preview, popped)

    def test_classic_randomizer_produces_valid_pieces_and_peeks(self) -> None:
        rng = ClassicRandomizer(seed=123)
        first = rng.peek(1)[0]
        self.assertEqual(first, rng.next_piece())
        draws = [rng.next_piece() for _ in range(100)]
        self.assertTrue(all(p in PIECE_KINDS for p in draws))
        # Ensure all 7 piece types appear over 100 draws.
        self.assertEqual(set(draws), set(PIECE_KINDS))


class TestRotationAndTSpin(unittest.TestCase):
    def test_classic_rotation_rejects_wall_kick(self) -> None:
        board = Board()
        # Vertical T hugging left wall (rotation 1 has cells at x+1 and x+2; shift x=-1 so minos at x=0,1).
        piece = Piece(kind="T", rotation=1, x=-1, y=10)
        self.assertTrue(board.is_valid(piece))
        # Rotating to 2 requires x=0 (needs +1 kick); Classic mode disallows wall kicks.
        self.assertFalse(try_rotate(piece, board, delta=1, use_srs=False))
        self.assertEqual(piece.rotation, 1)

    def test_modern_srs_allows_wall_kick(self) -> None:
        board = Board()
        piece = Piece(kind="T", rotation=1, x=-1, y=10)
        self.assertTrue(try_rotate(piece, board, delta=1, use_srs=True))
        self.assertEqual(piece.rotation, 2)
        self.assertEqual(piece.x, 0)
        self.assertTrue(piece.last_action_was_rotation)

    def test_i_piece_srs_kick_from_right_wall(self) -> None:
        board = Board()
        # Vertical I in state 1 occupies col x+2; at x=7 it sits against right wall (col 9).
        piece = Piece(kind="I", rotation=1, x=7, y=10)
        self.assertTrue(board.is_valid(piece))
        self.assertFalse(try_rotate(piece, board, delta=1, use_srs=False))
        self.assertTrue(try_rotate(piece, board, delta=1, use_srs=True))
        self.assertEqual(piece.rotation, 2)
        self.assertTrue(board.is_valid(piece))

    def test_tspin_detection_three_corners(self) -> None:
        board = Board()
        # Place T at x=4, y=20 (center at 5, 21), facing down (rot=2).
        # Occupy 3 corners around (5,21): (4,20), (6,20), (4,22), (6,22)
        board.grid[20][4] = "J"
        board.grid[22][4] = "L"
        board.grid[22][6] = "S"
        piece = Piece(kind="T", rotation=2, x=4, y=20, last_action_was_rotation=True, last_kick_index=0)
        self.assertEqual(detect_tspin(piece, board), "tspin")

        # Without rotation as last action, not a T-Spin.
        piece.last_action_was_rotation = False
        self.assertIsNone(detect_tspin(piece, board))


if __name__ == "__main__":
    unittest.main()
