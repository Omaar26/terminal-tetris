"""Tests for TrueColor ANSI Renderer frame sizing, alignment, themes, and screens."""

from __future__ import annotations

import unittest

from tetris.constants import GameMode
from tetris.game import GameScreen, GameState
from tetris.renderer import MIN_COLS, MIN_ROWS, RenderContext, Renderer, visible_len
from tetris.themes import THEME_ORDER, get_theme


class TestRenderer(unittest.TestCase):
    def test_all_themes_and_screens_render_exact_dimensions(self) -> None:
        renderer = Renderer()
        cols, rows = 90, 30

        for theme_key in THEME_ORDER:
            for ascii_mode in (False, True):
                for mode in (GameMode.CLASSIC, GameMode.MARATHON):
                    state = GameState(mode=mode)
                    ctx = RenderContext(theme=get_theme(theme_key), ascii_mode=ascii_mode)

                    # Title screen
                    frame_title = renderer.render(state, ctx, term_size=(cols, rows))
                    lines = frame_title.split("\r\n")
                    self.assertEqual(len(lines), rows)
                    for ln in lines:
                        self.assertEqual(visible_len(ln), cols)

                    # Active gameplay
                    state.start_game(seed=7)
                    frame_play = renderer.render(state, ctx, term_size=(cols, rows))
                    lines = frame_play.split("\r\n")
                    self.assertEqual(len(lines), rows)
                    for ln in lines:
                        self.assertEqual(visible_len(ln), cols)

                    # Paused & Game Over overlays
                    state.screen = GameScreen.PAUSED
                    frame_pause = renderer.render(state, ctx, term_size=(cols, rows))
                    self.assertIn("PAUSED", frame_pause)
                    self.assertEqual(len(frame_pause.split("\r\n")), rows)

                    state.screen = GameScreen.GAME_OVER
                    frame_over = renderer.render(state, ctx, term_size=(cols, rows))
                    self.assertIn("GAME OVER", frame_over)
                    self.assertEqual(len(frame_over.split("\r\n")), rows)

    def test_small_terminal_warning(self) -> None:
        renderer = Renderer()
        state = GameState(mode=GameMode.CLASSIC)
        ctx = RenderContext(theme=get_theme("classic"))
        frame = renderer.render(state, ctx, term_size=(MIN_COLS - 10, MIN_ROWS - 5))
        self.assertIn("Terminal too small", frame)

    def test_minimum_68x24_and_standard_80x24_fit_cleanly(self) -> None:
        renderer = Renderer()
        for cols, rows in ((MIN_COLS, MIN_ROWS), (80, 24)):
            for theme_key in THEME_ORDER:
                for mode in (GameMode.CLASSIC, GameMode.MARATHON):
                    for hd_enabled in (True, False):
                        state = GameState(mode=mode, hard_drop_enabled=hd_enabled)
                        for menu_step in (0, 1):
                            ctx = RenderContext(theme=get_theme(theme_key), menu_step=menu_step)
                            frame_title = renderer.render(state, ctx, term_size=(cols, rows))
                            self.assertNotIn("Terminal too small", frame_title)
                            lines = frame_title.split("\r\n")
                            self.assertEqual(len(lines), rows)
                            for ln in lines:
                                self.assertEqual(visible_len(ln), cols)

                        ctx = RenderContext(theme=get_theme(theme_key))
                        state.start_game(seed=1)
                        frame_play = renderer.render(state, ctx, term_size=(cols, rows))
                        lines = frame_play.split("\r\n")
                        self.assertEqual(len(lines), rows)
                        for ln in lines:
                            self.assertEqual(visible_len(ln), cols)


if __name__ == "__main__":
    unittest.main()
