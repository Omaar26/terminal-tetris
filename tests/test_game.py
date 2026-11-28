"""Tests for GameState covering Classic (old rules) and Modern modes."""

from __future__ import annotations

import unittest

from tetris.constants import (
    BOARD_WIDTH,
    LINE_CLEAR_ANIM_SECONDS,
    LOCK_DELAY_SECONDS,
    SPRINT_TARGET_LINES,
    TOTAL_HEIGHT,
    ULTRA_DURATION_SECONDS,
    GameMode,
)
from tetris.game import GameScreen, GameState
from tetris.pieces import Piece


class TestClassicMode(unittest.TestCase):
    def test_classic_rules_defaults(self) -> None:
        game = GameState(mode=GameMode.CLASSIC)
        game.start_game(seed=10)
        self.assertEqual(game.screen, GameScreen.PLAYING)
        self.assertEqual(game.level, 0)
        self.assertFalse(game.ghost_enabled)
        self.assertEqual(len(game.next_queue()), 1)
        # Hold and 180 flip are disabled in Classic mode.
        self.assertFalse(game.hold_piece())
        self.assertFalse(game.rotate(2))

    def test_classic_hard_drop_works_and_scores(self) -> None:
        game = GameState(mode=GameMode.CLASSIC)
        game.start_game(seed=10)
        self.assertTrue(game.hard_drop())
        self.assertGreater(game.score, 0)
        self.assertEqual(game.pieces_placed, 1)

    def test_classic_nes_tetris_scoring_and_level_up(self) -> None:
        game = GameState(mode=GameMode.CLASSIC)
        game.start_game(seed=10)
        # Build a 4-row well leaving col 9 open.
        for r in range(TOTAL_HEIGHT - 4, TOTAL_HEIGHT):
            for c in range(BOARD_WIDTH - 1):
                game.board.grid[r][c] = "J"

        # Place vertical I piece aligned at col 9 (rot=1 uses x+2, so x=7 -> col 9).
        game.active = Piece(kind="I", rotation=1, x=7, y=TOTAL_HEIGHT - 4)
        game.score = 0
        game.lines = 6  # After 4 lines -> 10 lines -> Level 1!
        game.hard_drop()
        self.assertEqual(len(game.clearing_rows), 4)
        # Advance past line-clear flash animation.
        game.tick(LINE_CLEAR_ANIM_SECONDS + 0.05)
        self.assertEqual(game.lines, 10)
        self.assertEqual(game.score, 1200 * (0 + 1))
        self.assertEqual(game.level, 1)
        self.assertIn("tetris", game.sound_events)
        self.assertIn("level_up", game.sound_events)

    def test_classic_immediate_gravity_lock(self) -> None:
        game = GameState(mode=GameMode.CLASSIC)
        game.start_game(seed=5)
        assert game.active is not None
        game.active.y = game.board.ghost_y(game.active)
        # Next gravity tick should lock immediately and emit the tactile lock SFX.
        game.tick(1.0)
        self.assertEqual(game.pieces_placed, 1)
        self.assertIn("lock", game.sound_events)

    def test_hard_drop_disabled_blocks_hard_drop(self) -> None:
        game = GameState(mode=GameMode.CLASSIC, hard_drop_enabled=False)
        game.start_game(seed=10)
        assert game.active is not None
        start_y = game.active.y
        self.assertFalse(game.hard_drop())
        self.assertEqual(game.active.y, start_y)
        self.assertEqual(game.pieces_placed, 0)

    def test_cannot_rotate_when_touching_locked_piece(self) -> None:
        for mode in (GameMode.CLASSIC, GameMode.MARATHON):
            game = GameState(mode=mode)
            game.start_game(seed=10)
            # T piece at x=4, y=10 occupies (5,10), (4,11), (5,11), (6,11).
            game.active = Piece(kind="T", rotation=0, x=4, y=10)
            # Empty board -> rotates cleanly.
            self.assertTrue(game.rotate(1))
            game.active = Piece(kind="T", rotation=0, x=4, y=10)

            # Locked block directly below -> rotation blocked.
            game.board.grid[12][5] = "J"
            self.assertFalse(game.rotate(1))
            self.assertFalse(game.rotate(-1))
            self.assertEqual(game.active.rotation, 0)
            game.board.grid[12][5] = None

            # Locked block touching on the right side -> rotation blocked.
            game.board.grid[11][7] = "L"
            self.assertFalse(game.rotate(1))
            self.assertEqual(game.active.rotation, 0)

            # Move 1 cell left (away from the locked piece) -> rotation allowed again!
            self.assertTrue(game.move_horizontal(-1))
            self.assertTrue(game.rotate(1))
            self.assertEqual(game.active.rotation, 1)


class TestModernModes(unittest.TestCase):
    def test_modern_marathon_hold_and_queue(self) -> None:
        game = GameState(mode=GameMode.MARATHON)
        game.start_game(seed=99)
        self.assertTrue(game.ghost_enabled)
        self.assertEqual(len(game.next_queue()), 4)
        assert game.active is not None
        first_kind = game.active.kind
        self.assertTrue(game.hold_piece())
        self.assertEqual(game.hold_kind, first_kind)
        # Cannot hold twice before locking a piece.
        self.assertFalse(game.hold_piece())
        game.hard_drop()
        self.assertTrue(game.hold_piece())

    def test_modern_lock_delay_allows_tuck_before_lock(self) -> None:
        game = GameState(mode=GameMode.MARATHON)
        game.start_game(seed=99)
        assert game.active is not None
        game.active.y = game.board.ghost_y(game.active)
        # Half of lock delay passes -> still active!
        game.tick(LOCK_DELAY_SECONDS * 0.6)
        self.assertEqual(game.pieces_placed, 0)
        # Moving horizontally resets lock timer.
        game.move_horizontal(-1)
        game.tick(LOCK_DELAY_SECONDS * 0.6)
        self.assertEqual(game.pieces_placed, 0)
        # Waiting full lock delay locks piece.
        game.tick(LOCK_DELAY_SECONDS + 0.05)
        self.assertEqual(game.pieces_placed, 1)

    def test_modern_back_to_back_tetris_bonus(self) -> None:
        game = GameState(mode=GameMode.MARATHON)
        game.start_game(seed=1)

        def score_tetris() -> int:
            before = game.score
            for r in range(TOTAL_HEIGHT - 4, TOTAL_HEIGHT):
                for c in range(BOARD_WIDTH - 1):
                    game.board.grid[r][c] = "L"
            game.active = Piece(kind="I", rotation=1, x=7, y=TOTAL_HEIGHT - 4)
            game.hard_drop()
            game.tick(LINE_CLEAR_ANIM_SECONDS + 0.05)
            return game.score - before

        first_pts = score_tetris()
        # First Tetris at level 1 = 800 + Perfect Clear 2000 = 2800 (since board empties!).
        self.assertEqual(first_pts, 800 + 2000)
        self.assertTrue(game.back_to_back)

        # Leave an extra block above row -4 so second isn't a Perfect Clear, isolating B2B + Combo.
        game.board.grid[TOTAL_HEIGHT - 5][0] = "O"
        second_pts = score_tetris()
        # B2B Tetris = 800 * 1.5 = 1200, plus Combo x1 = +50 -> 1250!
        self.assertEqual(second_pts, 1250)

    def test_sprint_victory_at_40_lines(self) -> None:
        game = GameState(mode=GameMode.SPRINT)
        game.start_game(seed=3)
        game.lines = SPRINT_TARGET_LINES - 1
        for c in range(BOARD_WIDTH - 1):
            game.board.grid[TOTAL_HEIGHT - 1][c] = "S"
        game.active = Piece(kind="I", rotation=1, x=7, y=TOTAL_HEIGHT - 4)
        game.hard_drop()
        game.tick(LINE_CLEAR_ANIM_SECONDS + 0.05)
        self.assertEqual(game.screen, GameScreen.VICTORY)
        self.assertEqual(game.remaining_lines(), 0)
        self.assertIn("victory", game.sound_events)

    def test_ultra_ends_at_two_minutes(self) -> None:
        game = GameState(mode=GameMode.ULTRA)
        game.start_game(seed=4)
        game.elapsed = ULTRA_DURATION_SECONDS - 0.05
        game.tick(0.1)
        self.assertEqual(game.screen, GameScreen.VICTORY)
        self.assertEqual(game.remaining_time(), 0.0)


if __name__ == "__main__":
    unittest.main()
