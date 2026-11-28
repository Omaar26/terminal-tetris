"""Tests for JSON high-score and preference persistence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tetris.constants import GameMode
from tetris.storage import Storage


class TestStorage(unittest.TestCase):
    def test_high_scores_sorting_and_top_five_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            store = Storage(path=path)

            self.assertTrue(store.record_result(GameMode.CLASSIC, 1000, 10, 1, 45.0))
            self.assertFalse(store.record_result(GameMode.CLASSIC, 500, 5, 0, 20.0))
            self.assertTrue(store.record_result(GameMode.CLASSIC, 5000, 32, 3, 120.0))
            for pts in (2000, 3000, 4000, 1500):
                store.record_result(GameMode.CLASSIC, pts, 15, 1, 60.0)

            reloaded = Storage(path=path)
            scores = reloaded.get_scores(GameMode.CLASSIC)
            self.assertEqual(len(scores), 5)
            self.assertEqual([e.score for e in scores], [5000, 4000, 3000, 2000, 1500])

    def test_sprint_sorts_by_fastest_time_and_ignores_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            store = Storage(path=path)

            # Incomplete Sprint runs should not be recorded.
            self.assertFalse(
                store.record_result(GameMode.SPRINT, 1200, 12, 1, 30.0, completed=False)
            )
            self.assertEqual(store.get_scores(GameMode.SPRINT), [])

            self.assertTrue(
                store.record_result(GameMode.SPRINT, 4000, 40, 1, 95.5, completed=True)
            )
            self.assertTrue(
                store.record_result(GameMode.SPRINT, 4200, 40, 1, 62.25, completed=True)
            )
            self.assertFalse(
                store.record_result(GameMode.SPRINT, 4500, 40, 1, 80.0, completed=True)
            )

            times = [e.elapsed for e in store.get_scores(GameMode.SPRINT)]
            self.assertEqual(times, [62.25, 80.0, 95.5])

    def test_preferences_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            store = Storage(path=path)
            store.set_preference("theme", "gameboy")
            store.set_preference("music_enabled", False)

            reloaded = Storage(path=path)
            self.assertEqual(reloaded.get_preference("theme", "classic"), "gameboy")
            self.assertFalse(reloaded.get_preference("music_enabled", True))


if __name__ == "__main__":
    unittest.main()
