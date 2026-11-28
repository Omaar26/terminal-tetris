"""Core constants, tetromino geometry, SRS kick tables, and speed/scoring curves."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

BOARD_WIDTH = 10
VISIBLE_HEIGHT = 20
BUFFER_HEIGHT = 4
TOTAL_HEIGHT = VISIBLE_HEIGHT + BUFFER_HEIGHT

PIECE_KINDS: tuple[str, ...] = ("I", "O", "T", "S", "Z", "J", "L")

# Canonical 4 rotation states per piece in screen coordinates (+x right, +y down).
TETROMINO_SHAPES: dict[str, tuple[tuple[tuple[int, int], ...], ...]] = {
    "I": (
        ((0, 1), (1, 1), (2, 1), (3, 1)),
        ((2, 0), (2, 1), (2, 2), (2, 3)),
        ((0, 2), (1, 2), (2, 2), (3, 2)),
        ((1, 0), (1, 1), (1, 2), (1, 3)),
    ),
    "O": (
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (2, 1)),
    ),
    "T": (
        ((1, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (1, 2)),
        ((1, 0), (0, 1), (1, 1), (1, 2)),
    ),
    "S": (
        ((1, 0), (2, 0), (0, 1), (1, 1)),
        ((1, 0), (1, 1), (2, 1), (2, 2)),
        ((1, 1), (2, 1), (0, 2), (1, 2)),
        ((0, 0), (0, 1), (1, 1), (1, 2)),
    ),
    "Z": (
        ((0, 0), (1, 0), (1, 1), (2, 1)),
        ((2, 0), (1, 1), (2, 1), (1, 2)),
        ((0, 1), (1, 1), (1, 2), (2, 2)),
        ((1, 0), (0, 1), (1, 1), (0, 2)),
    ),
    "J": (
        ((0, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (2, 0), (1, 1), (1, 2)),
        ((0, 1), (1, 1), (2, 1), (2, 2)),
        ((1, 0), (1, 1), (0, 2), (1, 2)),
    ),
    "L": (
        ((2, 0), (0, 1), (1, 1), (2, 1)),
        ((1, 0), (1, 1), (1, 2), (2, 2)),
        ((0, 1), (1, 1), (2, 1), (0, 2)),
        ((0, 0), (1, 0), (1, 1), (1, 2)),
    ),
}

# SRS wall-kick tables in screen coordinates (+x right, +y down).
JLSTZ_KICKS: dict[tuple[int, int], tuple[tuple[int, int], ...]] = {
    (0, 1): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (1, 0): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
    (1, 2): ((0, 0), (1, 0), (1, 1), (0, -2), (1, -2)),
    (2, 1): ((0, 0), (-1, 0), (-1, -1), (0, 2), (-1, 2)),
    (2, 3): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
    (3, 2): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (3, 0): ((0, 0), (-1, 0), (-1, 1), (0, -2), (-1, -2)),
    (0, 3): ((0, 0), (1, 0), (1, -1), (0, 2), (1, 2)),
    # 180-degree flips (Modern mode)
    (0, 2): ((0, 0), (0, -1), (1, -1), (-1, -1), (0, 1)),
    (2, 0): ((0, 0), (0, 1), (-1, 1), (1, 1), (0, -1)),
    (1, 3): ((0, 0), (1, 0), (1, -2), (1, -1), (-1, 0)),
    (3, 1): ((0, 0), (-1, 0), (-1, -2), (-1, -1), (1, 0)),
}

I_KICKS: dict[tuple[int, int], tuple[tuple[int, int], ...]] = {
    (0, 1): ((0, 0), (-2, 0), (1, 0), (-2, 1), (1, -2)),
    (1, 0): ((0, 0), (2, 0), (-1, 0), (2, -1), (-1, 2)),
    (1, 2): ((0, 0), (-1, 0), (2, 0), (-1, -2), (2, 1)),
    (2, 1): ((0, 0), (1, 0), (-2, 0), (1, 2), (-2, -1)),
    (2, 3): ((0, 0), (2, 0), (-1, 0), (2, -1), (-1, 2)),
    (3, 2): ((0, 0), (-2, 0), (1, 0), (-2, 1), (1, -2)),
    (3, 0): ((0, 0), (1, 0), (-2, 0), (1, 2), (-2, -1)),
    (0, 3): ((0, 0), (-1, 0), (2, 0), (-1, -2), (2, 1)),
    # 180-degree flips
    (0, 2): ((0, 0), (0, -1), (0, 1)),
    (2, 0): ((0, 0), (0, 1), (0, -1)),
    (1, 3): ((0, 0), (1, 0), (-1, 0)),
    (3, 1): ((0, 0), (-1, 0), (1, 0)),
}

# Classic NES frames-per-drop converted to seconds (at 60Hz).
CLASSIC_GRAVITY_SECONDS: tuple[float, ...] = (
    48 / 60,  # Lv 0
    43 / 60,  # Lv 1
    38 / 60,  # Lv 2
    33 / 60,  # Lv 3
    28 / 60,  # Lv 4
    23 / 60,  # Lv 5
    18 / 60,  # Lv 6
    13 / 60,  # Lv 7
    8 / 60,   # Lv 8
    6 / 60,   # Lv 9
    5 / 60,   # Lv 10
    5 / 60,   # Lv 11
    5 / 60,   # Lv 12
    4 / 60,   # Lv 13
    4 / 60,   # Lv 14
    4 / 60,   # Lv 15
    3 / 60,   # Lv 16
    3 / 60,   # Lv 17
    3 / 60,   # Lv 18
    2 / 60,   # Lv 19+
)

# Modern Guideline gravity curve (seconds per row, Lv 1..15+).
MODERN_GRAVITY_SECONDS: tuple[float, ...] = (
    1.000,  # Lv 1
    0.793,  # Lv 2
    0.618,  # Lv 3
    0.473,  # Lv 4
    0.355,  # Lv 5
    0.262,  # Lv 6
    0.190,  # Lv 7
    0.135,  # Lv 8
    0.094,  # Lv 9
    0.064,  # Lv 10
    0.043,  # Lv 11
    0.028,  # Lv 12
    0.018,  # Lv 13
    0.012,  # Lv 14
    0.008,  # Lv 15+
)

# Classic NES line-clear base scores multiplied by (level + 1).
CLASSIC_LINE_SCORES: dict[int, int] = {
    1: 40,
    2: 100,
    3: 300,
    4: 1200,
}

# Modern Guideline base scores multiplied by level.
MODERN_LINE_SCORES: dict[int, int] = {
    1: 100,
    2: 300,
    3: 500,
    4: 800,
}

MODERN_TSPIN_SCORES: dict[int, int] = {
    0: 400,
    1: 800,
    2: 1200,
    3: 1600,
}

MODERN_TSPIN_MINI_SCORES: dict[int, int] = {
    0: 100,
    1: 200,
    2: 400,
}

PERFECT_CLEAR_SCORES: dict[int, int] = {
    1: 800,
    2: 1200,
    3: 1800,
    4: 2000,
}

LOCK_DELAY_SECONDS = 0.50
MAX_LOCK_RESETS = 15
LINE_CLEAR_ANIM_SECONDS = 0.18
CALLOUT_DURATION_SECONDS = 1.45
SPRINT_TARGET_LINES = 40
ULTRA_DURATION_SECONDS = 120.0
SOFT_DROP_MIN_INTERVAL = 0.04


class GameMode(str, Enum):
    CLASSIC = "classic"
    MARATHON = "marathon"
    SPRINT = "sprint"
    ULTRA = "ultra"


MODE_ORDER: tuple[GameMode, ...] = (
    GameMode.CLASSIC,
    GameMode.MARATHON,
    GameMode.SPRINT,
    GameMode.ULTRA,
)

MODE_LABELS: dict[GameMode, str] = {
    GameMode.CLASSIC: "Classic (Old Rules)",
    GameMode.MARATHON: "Modern Marathon",
    GameMode.SPRINT: "40-Line Sprint",
    GameMode.ULTRA: "2-Minute Ultra",
}

MODE_DESCRIPTIONS: dict[GameMode, str] = {
    GameMode.CLASSIC: "NES RNG, classic rotation, 1 Next, no Hold (Hard Drop opt.)",
    GameMode.MARATHON: "7-bag, SRS wall kicks, Hold, Ghost, 4 Next, T-Spins & Combos",
    GameMode.SPRINT: "Modern rules — clear 40 lines as fast as possible",
    GameMode.ULTRA: "Modern rules — score maximum points in 2 minutes",
}


@dataclass(frozen=True)
class RulesConfig:
    """Mechanics toggles derived from the selected game mode."""

    use_7bag: bool
    use_srs_kicks: bool
    allow_hold: bool
    allow_hard_drop: bool
    default_ghost: bool
    next_queue_size: int
    use_lock_delay: bool
    classic_scoring: bool
    allow_180_flip: bool
    min_level: int
    max_start_level: int


def rules_for_mode(mode: GameMode) -> RulesConfig:
    """Return the ruleset configuration for a given GameMode."""
    if mode == GameMode.CLASSIC:
        return RulesConfig(
            use_7bag=False,
            use_srs_kicks=False,
            allow_hold=False,
            allow_hard_drop=True,
            default_ghost=False,
            next_queue_size=1,
            use_lock_delay=False,
            classic_scoring=True,
            allow_180_flip=False,
            min_level=0,
            max_start_level=15,
        )
    return RulesConfig(
        use_7bag=True,
        use_srs_kicks=True,
        allow_hold=True,
        allow_hard_drop=True,
        default_ghost=True,
        next_queue_size=4,
        use_lock_delay=True,
        classic_scoring=False,
        allow_180_flip=True,
        min_level=1,
        max_start_level=15,
    )


def gravity_interval(level: int, classic: bool) -> float:
    """Return drop interval in seconds for the given level and ruleset."""
    if classic:
        idx = max(0, min(level, len(CLASSIC_GRAVITY_SECONDS) - 1))
        return CLASSIC_GRAVITY_SECONDS[idx]
    idx = max(0, min(level - 1, len(MODERN_GRAVITY_SECONDS) - 1))
    return MODERN_GRAVITY_SECONDS[idx]
