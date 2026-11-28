"""Cross-platform raw TTY non-blocking keyboard input reader (POSIX termios + Windows msvcrt)."""

from __future__ import annotations

import os
import sys
from enum import Enum

if sys.platform != "win32":
    import select
    import termios
    import tty
else:
    import ctypes
    import msvcrt


class Action(str, Enum):
    LEFT = "left"
    RIGHT = "right"
    DOWN = "down"
    UP = "up"
    HARD_DROP = "hard_drop"
    ROTATE_CW = "rotate_cw"
    ROTATE_CCW = "rotate_ccw"
    ROTATE_180 = "rotate_180"
    HOLD = "hold"
    PAUSE = "pause"
    TOGGLE_MUSIC = "toggle_music"
    TOGGLE_SFX = "toggle_sfx"
    CYCLE_THEME = "cycle_theme"
    TOGGLE_GHOST = "toggle_ghost"
    TOGGLE_HARD_DROP = "toggle_hard_drop"
    RESTART = "restart"
    CONFIRM = "confirm"
    BACK = "back"
    QUIT = "quit"


_CHAR_MAP: dict[str, Action] = {
    "a": Action.LEFT,
    "A": Action.LEFT,
    "d": Action.RIGHT,
    "D": Action.RIGHT,
    "s": Action.DOWN,
    "S": Action.DOWN,
    "w": Action.UP,
    "W": Action.UP,
    "x": Action.ROTATE_CW,
    "X": Action.ROTATE_CW,
    "z": Action.ROTATE_CCW,
    "Z": Action.ROTATE_CCW,
    "e": Action.ROTATE_180,
    "E": Action.ROTATE_180,
    " ": Action.HARD_DROP,
    "c": Action.HOLD,
    "C": Action.HOLD,
    "\t": Action.HOLD,
    "p": Action.PAUSE,
    "P": Action.PAUSE,
    "m": Action.TOGGLE_MUSIC,
    "M": Action.TOGGLE_MUSIC,
    "n": Action.TOGGLE_SFX,
    "N": Action.TOGGLE_SFX,
    "t": Action.CYCLE_THEME,
    "T": Action.CYCLE_THEME,
    "g": Action.TOGGLE_GHOST,
    "G": Action.TOGGLE_GHOST,
    "h": Action.TOGGLE_HARD_DROP,
    "H": Action.TOGGLE_HARD_DROP,
    "r": Action.RESTART,
    "R": Action.RESTART,
    "\r": Action.CONFIRM,
    "\n": Action.CONFIRM,
    "q": Action.QUIT,
    "Q": Action.QUIT,
    "\x03": Action.QUIT,  # Ctrl+C
}

_CSI_MAP: dict[str, Action] = {
    "A": Action.UP,
    "B": Action.DOWN,
    "C": Action.RIGHT,
    "D": Action.LEFT,
}

_WIN_EXT_MAP: dict[str, Action] = {
    "H": Action.UP,
    "P": Action.DOWN,
    "K": Action.LEFT,
    "M": Action.RIGHT,
}


def _enable_windows_ansi() -> None:
    """Enable Virtual Terminal ANSI processing on Windows consoles."""
    if sys.platform != "win32":
        return
    try:
        kernel32 = ctypes.windll.kernel32
        std_out = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(std_out, ctypes.byref(mode)):
            # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
            kernel32.SetConsoleMode(std_out, mode.value | 0x0004)
    except Exception:
        pass


class RawInput:
    """Context manager for non-blocking TTY input on Linux, macOS, and Windows."""

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdin
        self._fd = self._stream.fileno() if sys.platform != "win32" else -1
        self._old_settings: list | None = None

    def __enter__(self) -> RawInput:
        if sys.platform == "win32":
            _enable_windows_ansi()
        elif os.isatty(self._fd):
            self._old_settings = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.restore()

    def restore(self) -> None:
        if sys.platform != "win32" and self._old_settings is not None:
            try:
                termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old_settings)
            except termios.error:
                pass
            self._old_settings = None

    def _has_data(self, timeout: float = 0.0) -> bool:
        rlist, _, _ = select.select([self._fd], [], [], timeout)
        return bool(rlist)

    def _read_byte(self) -> bytes:
        try:
            return os.read(self._fd, 1)
        except OSError:
            return b""

    def poll_actions(self, max_events: int = 8) -> list[Action]:
        """Drain currently queued key presses and return parsed Actions."""
        if sys.platform == "win32":
            return self._poll_windows(max_events)
        return self._poll_posix(max_events)

    def _poll_windows(self, max_events: int) -> list[Action]:
        actions: list[Action] = []
        while len(actions) < max_events and msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                if msvcrt.kbhit():
                    code = msvcrt.getwch()
                    mapped = _WIN_EXT_MAP.get(code)
                    if mapped is not None:
                        actions.append(mapped)
                continue
            if ch == "\x1b":
                actions.append(Action.BACK)
                continue
            mapped = _CHAR_MAP.get(ch)
            if mapped is not None:
                actions.append(mapped)
        return actions

    def _poll_posix(self, max_events: int) -> list[Action]:
        actions: list[Action] = []
        while len(actions) < max_events and self._has_data(0.0):
            ch = self._read_byte()
            if not ch:
                break
            if ch == b"\x1b":
                action = self._parse_escape()
                if action is not None:
                    actions.append(action)
                continue
            try:
                decoded = ch.decode("utf-8", errors="ignore")
            except UnicodeDecodeError:
                continue
            mapped = _CHAR_MAP.get(decoded)
            if mapped is not None:
                actions.append(mapped)
        return actions

    def _parse_escape(self) -> Action | None:
        # Wait briefly to distinguish standalone Esc from CSI/SS3 arrow sequences.
        if not self._has_data(0.012):
            return Action.BACK
        second = self._read_byte()
        if second in (b"[", b"O"):
            if not self._has_data(0.012):
                return Action.BACK
            third = self._read_byte()
            code = third.decode("ascii", errors="ignore")
            if code in _CSI_MAP:
                return _CSI_MAP[code]
            # Drain extended CSI parameters (e.g. Home/End/Delete ending in ~ or letter).
            for _ in range(6):
                if code.isalpha() or code == "~":
                    break
                if not self._has_data(0.005):
                    break
                code = self._read_byte().decode("ascii", errors="ignore")
            return None
        return Action.BACK
