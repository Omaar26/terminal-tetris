"""Tests for Board collision, ghost drop, line clearing, and Perfect Clear."""

from __future__ import annotations

import unittest

from tetris.board import Board
from tetris.constants import BOARD_WIDTH, TOTAL_HEIGHT
from tetris.pieces import Piece


class TestBoard(unittest.TestCase):
    def test_bounds_and_collision(self) -> None:
        board = Board()
        piece = Piece(kind="O", rotation=0, x=3, y=5)
        self.assertTrue(board.is_valid(piece))
        self.assertFalse(board.is_valid(piece, dx=-5))
        self.assertFalse(board.is_valid(piece, dx=6))
        self.assertFalse(board.is_valid(piece, dy=TOTAL_HEIGHT))

    def test_ghost_y_lands_on_floor_and_stack(self) -> None:
        board = Board()
        # O piece occupies rows y and y+1 -> lowest y on empty board is TOTAL_HEIGHT - 2.
        piece = Piece(kind="O", rotation=0, x=3, y=4)
        self.assertEqual(board.ghost_y(piece), TOTAL_HEIGHT - 2)

        # Put obstacle at row TOTAL_HEIGHT - 3, col 4 -> piece lands one row above it.
        board.grid[TOTAL_HEIGHT - 3][4] = "I"
        self.assertEqual(board.ghost_y(piece), TOTAL_HEIGHT - 5)

    def test_line_clear_and_perfect_clear(self) -> None:
        board = Board()
        # Fill bottom two rows completely.
        for r in (TOTAL_HEIGHT - 1, TOTAL_HEIGHT - 2):
            for c in range(BOARD_WIDTH):
                board.grid[r][c] = "T"

        full = board.find_full_rows()
        self.assertEqual(full, [TOTAL_HEIGHT - 2, TOTAL_HEIGHT - 1])
        cleared = board.clear_rows(full)
        self.assertEqual(cleared, 2)
        self.assertTrue(board.is_empty())

    def test_clear_non_contiguous_rows_preserves_order(self) -> None:
        board = Board()
        for c in range(BOARD_WIDTH):
            board.grid[TOTAL_HEIGHT - 1][c] = "I"
            board.grid[TOTAL_HEIGHT - 3][c] = "I"
        board.grid[TOTAL_HEIGHT - 2][0] = "Z"

        full = board.find_full_rows()
        self.assertEqual(full, [TOTAL_HEIGHT - 3, TOTAL_HEIGHT - 1])
        board.clear_rows(full)
        # The survivor cell "Z" should drop down to the bottom row.
        self.assertEqual(board.grid[TOTAL_HEIGHT - 1][0], "Z")
        self.assertFalse(board.is_empty())

    def test_touches_locked_piece_orthogonal_only(self) -> None:
        board = Board()
        # O piece at x=3, y=10 occupies (4,10), (5,10), (4,11), (5,11).
        piece = Piece(kind="O", rotation=0, x=3, y=10)
        self.assertFalse(board.touches_locked_piece(piece))

        # Diagonal corner only -> NOT touching.
        board.grid[12][6] = "I"
        self.assertFalse(board.touches_locked_piece(piece))

        # Touching below -> True.
        board.grid[12][4] = "J"
        self.assertTrue(board.touches_locked_piece(piece))
        board.grid[12][4] = None

        # Touching on the left -> True.
        board.grid[10][3] = "L"
        self.assertTrue(board.touches_locked_piece(piece))
        board.grid[10][3] = None

        # Touching on the right -> True.
        board.grid[11][6] = "S"
        self.assertTrue(board.touches_locked_piece(piece))
        board.grid[11][6] = None

        # Touching above -> True.
        board.grid[9][5] = "Z"
        self.assertTrue(board.touches_locked_piece(piece))


if __name__ == "__main__":
    unittest.main()
