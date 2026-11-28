"""Persistent JSON storage for high scores and user preferences."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .constants import GameMode

MAX_SCORES_PER_MODE = 5


@dataclass
class ScoreEntry:
    score: int
    lines: int
    level: int
    elapsed: float
    date: str


def default_data_path() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
        return base / "terminal-tetris" / "data.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "terminal-tetris" / "data.json"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".local" / "share")
    return base / "terminal-tetris" / "data.json"


class Storage:
    """Manages local JSON persistence for high scores and preferences."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_data_path()
        self.scores: dict[str, list[ScoreEntry]] = {m.value: [] for m in GameMode}
        self.preferences: dict[str, object] = {
            "theme": "classic",
            "music_enabled": True,
            "sfx_enabled": True,
            "hard_drop_enabled": True,
        }
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return

        if isinstance(raw.get("preferences"), dict):
            self.preferences.update(raw["preferences"])

        raw_scores = raw.get("scores", {})
        if isinstance(raw_scores, dict):
            for mode in GameMode:
                entries = raw_scores.get(mode.value, [])
                parsed: list[ScoreEntry] = []
                if isinstance(entries, list):
                    for item in entries:
                        if isinstance(item, dict):
                            try:
                                parsed.append(
                                    ScoreEntry(
                                        score=int(item.get("score", 0)),
                                        lines=int(item.get("lines", 0)),
                                        level=int(item.get("level", 0)),
                                        elapsed=float(item.get("elapsed", 0.0)),
                                        date=str(item.get("date", "")),
                                    )
                                )
                            except (TypeError, ValueError):
                                continue
                self.scores[mode.value] = parsed[:MAX_SCORES_PER_MODE]

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "preferences": self.preferences,
                "scores": {
                    mode_key: [asdict(e) for e in entries]
                    for mode_key, entries in self.scores.items()
                },
            }
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass

    def get_scores(self, mode: GameMode) -> list[ScoreEntry]:
        return list(self.scores.get(mode.value, []))

    def best_score(self, mode: GameMode) -> ScoreEntry | None:
        entries = self.scores.get(mode.value, [])
        return entries[0] if entries else None

    def record_result(
        self,
        mode: GameMode,
        score: int,
        lines: int,
        level: int,
        elapsed: float,
        completed: bool = True,
    ) -> bool:
        """Record a finished run; returns True if it became the new #1 record."""
        if mode == GameMode.SPRINT and not completed:
            return False
        if mode != GameMode.SPRINT and score <= 0:
            return False

        entry = ScoreEntry(
            score=score,
            lines=lines,
            level=level,
            elapsed=round(elapsed, 2),
            date=datetime.now().strftime("%Y-%m-%d"),
        )
        entries = self.scores.setdefault(mode.value, [])
        prev_best = entries[0] if entries else None
        entries.append(entry)

        if mode == GameMode.SPRINT:
            # Fastest completion time wins.
            entries.sort(key=lambda e: (e.elapsed, -e.score))
        else:
            # Highest score wins.
            entries.sort(key=lambda e: (-e.score, -e.lines, e.elapsed))

        self.scores[mode.value] = entries[:MAX_SCORES_PER_MODE]
        self.save()

        if prev_best is None:
            return True
        if mode == GameMode.SPRINT:
            return entry.elapsed < prev_best.elapsed
        return entry.score > prev_best.score

    def set_preference(self, key: str, value: object) -> None:
        self.preferences[key] = value
        self.save()

    def get_preference(self, key: str, default: object) -> object:
        return self.preferences.get(key, default)
