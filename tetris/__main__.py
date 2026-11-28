"""CLI entry point for Terminal Tetris."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .app import TetrisApp
from .constants import GameMode
from .themes import THEME_ORDER


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="terminal-tetris",
        description="Play Tetris in your terminal with TrueColor visuals and 8-bit chiptune audio.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--mode",
        choices=[m.value for m in GameMode],
        default=GameMode.CLASSIC.value,
        help="Initial game mode (default: classic — authentic old rules with Hard Drop).",
    )
    parser.add_argument(
        "--theme",
        choices=list(THEME_ORDER),
        default=None,
        help="Visual color theme (classic, gameboy, neon, synthwave).",
    )
    parser.add_argument(
        "--level",
        type=int,
        default=None,
        help="Starting level (0-15 in Classic, 1-15 in Modern modes).",
    )
    parser.add_argument(
        "--play",
        action="store_true",
        help="Skip the title menu and start playing immediately.",
    )
    parser.add_argument(
        "--no-sound",
        action="store_true",
        help="Disable all music and sound effects.",
    )
    parser.add_argument(
        "--no-music",
        action="store_true",
        help="Disable background music while keeping sound effects.",
    )
    parser.add_argument(
        "--no-hard-drop",
        action="store_true",
        help="Disable Hard Drop (Space acts like Enter instead).",
    )
    parser.add_argument(
        "--ascii",
        action="store_true",
        help="Use pure ASCII characters instead of Unicode block/box glyphs.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print(
            "Terminal Tetris requires an interactive terminal (TTY).",
            file=sys.stderr,
        )
        return 1

    app = TetrisApp(
        mode=GameMode(args.mode),
        theme_key=args.theme,
        start_level=args.level,
        sound_enabled=not args.no_sound,
        music_enabled=not args.no_music,
        hard_drop_enabled=False if args.no_hard_drop else None,
        ascii_mode=args.ascii,
        auto_start=args.play,
    )
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
