"""Tests for TetrisApp action routing, Hard Drop toggle, and Space-as-Enter behavior."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tetris.app import TetrisApp
from tetris.constants import GameMode
from tetris.game import GameScreen
from tetris.input import Action
from tetris.storage import Storage


class TestTetrisAppHardDropOption(unittest.TestCase):
    def test_hard_drop_toggle_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            store = Storage(path=path)
            app = TetrisApp(sound_enabled=False, storage=store)
            try:
                self.assertTrue(app.state.hard_drop_enabled)
                app.handle_action(Action.TOGGLE_HARD_DROP)
                self.assertFalse(app.state.hard_drop_enabled)
                # Persists across sessions
                reloaded = Storage(path=path)
                self.assertFalse(reloaded.get_preference("hard_drop_enabled", True))
            finally:
                app.audio.close()

    def test_space_acts_like_enter_when_hard_drop_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = Storage(path=Path(tmp) / "data.json")
            app = TetrisApp(
                mode=GameMode.CLASSIC,
                sound_enabled=False,
                hard_drop_enabled=False,
                storage=store,
            )
            try:
                # 1. TITLE Step 1 -> Step 2 -> PLAYING: Space acts just like Enter
                self.assertEqual(app.state.screen, GameScreen.TITLE)
                self.assertEqual(app.menu_step, 0)
                app.handle_action(Action.HARD_DROP)  # First Space -> Step 2 (Settings)
                self.assertEqual(app.state.screen, GameScreen.TITLE)
                self.assertEqual(app.menu_step, 1)
                app.handle_action(Action.HARD_DROP)  # Second Space -> Starts game
                self.assertEqual(app.state.screen, GameScreen.PLAYING)

                # 2. PLAYING: Space does NOT hard drop (acts like Enter)
                assert app.state.active is not None
                y_before = app.state.active.y
                app.handle_action(Action.HARD_DROP)
                self.assertEqual(app.state.pieces_placed, 0)
                self.assertEqual(app.state.active.y, y_before)

                # 3. PAUSED: Space resumes game (just like Enter)
                app.handle_action(Action.PAUSE)
                self.assertEqual(app.state.screen, GameScreen.PAUSED)
                app.handle_action(Action.HARD_DROP)
                self.assertEqual(app.state.screen, GameScreen.PLAYING)

                # 4. GAME_OVER: Space restarts game (just like Enter)
                app.state.screen = GameScreen.GAME_OVER
                app.handle_action(Action.HARD_DROP)
                self.assertEqual(app.state.screen, GameScreen.PLAYING)
            finally:
                app.audio.close()

    def test_space_hard_drops_when_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = Storage(path=Path(tmp) / "data.json")
            app = TetrisApp(
                mode=GameMode.CLASSIC,
                sound_enabled=False,
                hard_drop_enabled=True,
                auto_start=True,
                storage=store,
            )
            try:
                app.handle_action(Action.HARD_DROP)
                self.assertEqual(app.state.pieces_placed, 1)
                # When paused with hard drop enabled, Space is NOT Enter so stays paused.
                app.handle_action(Action.PAUSE)
                self.assertEqual(app.state.screen, GameScreen.PAUSED)
                app.handle_action(Action.HARD_DROP)
                self.assertEqual(app.state.screen, GameScreen.PAUSED)
            finally:
                app.audio.close()

    def test_two_step_title_menu_mode_then_settings_then_start(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = Storage(path=Path(tmp) / "data.json")
            app = TetrisApp(sound_enabled=False, storage=store)
            try:
                # Step 1: Select mode (Classic -> Modern Marathon)
                self.assertEqual(app.menu_step, 0)
                self.assertEqual(app.state.mode, GameMode.CLASSIC)
                app.handle_action(Action.DOWN)
                self.assertEqual(app.state.mode, GameMode.MARATHON)
                self.assertEqual(app.state.start_level, 1)

                # First Enter -> Step 2 (Settings), still on TITLE screen
                app.handle_action(Action.CONFIRM)
                self.assertEqual(app.state.screen, GameScreen.TITLE)
                self.assertEqual(app.menu_step, 1)
                self.assertEqual(app.menu_row, 0)

                # Dial Start Level up to 4
                for _ in range(3):
                    app.handle_action(Action.RIGHT)
                self.assertEqual(app.state.start_level, 4)

                # Move down to Hard Drop and disable it
                app.handle_action(Action.DOWN)
                self.assertEqual(app.menu_row, 1)
                app.handle_action(Action.LEFT)
                self.assertFalse(app.state.hard_drop_enabled)

                # Esc returns to Step 1 (Mode selection) without quitting
                app.handle_action(Action.BACK)
                self.assertTrue(app._running)
                self.assertEqual(app.menu_step, 0)

                # Confirm back to Step 2, then second Enter starts the game!
                app.handle_action(Action.CONFIRM)
                self.assertEqual(app.menu_step, 1)
                app.handle_action(Action.CONFIRM)
                self.assertEqual(app.state.screen, GameScreen.PLAYING)
                self.assertEqual(app.state.mode, GameMode.MARATHON)
                self.assertEqual(app.state.level, 4)
                self.assertFalse(app.state.hard_drop_enabled)
            finally:
                app.audio.close()


if __name__ == "__main__":
    unittest.main()
