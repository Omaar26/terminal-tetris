"""Flicker-free 24-bit TrueColor ANSI terminal renderer."""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass

from .constants import (
    BOARD_WIDTH,
    BUFFER_HEIGHT,
    MODE_DESCRIPTIONS,
    MODE_LABELS,
    MODE_ORDER,
    TETROMINO_SHAPES,
    VISIBLE_HEIGHT,
    GameMode,
)
from .game import GameScreen, GameState
from .storage import ScoreEntry
from .themes import BOLD, DIM, RESET, Theme, bg, brighten, fg

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

MIN_COLS = 68
MIN_ROWS = 24

# 5-row block-letter TETRIS logo with per-letter piece colors.
_LOGO_LETTERS: list[tuple[str, tuple[str, ...]]] = [
    ("Z", ("███", " █ ", " █ ", " █ ", " █ ")),
    ("L", ("███", "█  ", "██ ", "█  ", "███")),
    ("O", ("███", " █ ", " █ ", " █ ", " █ ")),
    ("S", ("██ ", "█ █", "██ ", "█ █", "█ █")),
    ("I", ("███", " █ ", " █ ", " █ ", "███")),
    ("T", (" ██", "█  ", " █ ", "  █", "██ ")),
]


def visible_len(text: str) -> int:
    return len(ANSI_RE.sub("", text))


def pad_visible(text: str, width: int, fill_bg: str = "") -> str:
    vlen = visible_len(text)
    if vlen >= width:
        return text
    pad = " " * (width - vlen)
    return f"{text}{fill_bg}{pad}{RESET}" if fill_bg else f"{text}{pad}"


def center_visible(text: str, width: int, fill_bg: str = "") -> str:
    vlen = visible_len(text)
    if vlen >= width:
        return text
    left = (width - vlen) // 2
    right = width - vlen - left
    if fill_bg:
        return f"{fill_bg}{' ' * left}{text}{fill_bg}{' ' * right}{RESET}"
    return f"{' ' * left}{text}{' ' * right}"


def format_time(seconds: float) -> str:
    total = max(0.0, seconds)
    mins = int(total // 60)
    secs = total % 60
    return f"{mins:02d}:{secs:05.2f}"


def format_clock_short(seconds: float) -> str:
    total = max(0.0, seconds)
    mins = int(total // 60)
    secs = int(total % 60)
    return f"{mins:02d}:{secs:02d}"


@dataclass
class RenderContext:
    """UI metadata passed alongside GameState to the renderer."""

    theme: Theme
    ascii_mode: bool = False
    music_enabled: bool = True
    sfx_enabled: bool = True
    audio_available: bool = True
    menu_step: int = 0
    menu_row: int = 0
    high_scores: list[ScoreEntry] | None = None
    best_entry: ScoreEntry | None = None
    anim_tick: float = 0.0


class TerminalScreen:
    """Context manager for Alternate Screen Buffer and hidden cursor."""

    def __init__(self, stream=None) -> None:
        self._stream = stream or sys.stdout
        self._active = False

    def __enter__(self) -> TerminalScreen:
        self.enter()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.leave()

    def _write_raw(self, data: str) -> None:
        if sys.platform == "win32":
            self._stream.write(data)
            self._stream.flush()
            return
        raw = data.encode("utf-8", errors="replace")
        try:
            os.write(self._stream.fileno(), raw)
        except (OSError, AttributeError, ValueError):
            self._stream.write(data)
            self._stream.flush()

    def enter(self) -> None:
        if not self._active:
            # Alt screen + hide cursor + clear screen
            self._write_raw("\x1b[?1049h\x1b[?25l\x1b[2J\x1b[H")
            self._active = True

    def leave(self) -> None:
        if self._active:
            # Show cursor + reset attributes + leave alt screen
            self._write_raw("\x1b[0m\x1b[?25h\x1b[?1049l")
            self._active = False

    def present(self, frame: str) -> None:
        # Wrap frame in DEC synchronized output (2026) for zero-flicker redraws.
        payload = f"\x1b[?2026h\x1b[H{frame}\x1b[?2026l"
        self._write_raw(payload)


class Renderer:
    """Builds complete ANSI TrueColor frames for Title, Gameplay, and Overlays."""

    def terminal_size(self) -> tuple[int, int]:
        size = shutil.get_terminal_size(fallback=(80, 24))
        return (size.columns, size.lines)

    def render(
        self,
        state: GameState,
        ctx: RenderContext,
        term_size: tuple[int, int] | None = None,
    ) -> str:
        cols, rows = term_size or self.terminal_size()
        if cols < MIN_COLS or rows < MIN_ROWS:
            return self._render_too_small(cols, rows, ctx)

        if state.screen == GameScreen.TITLE:
            lines = self._build_title_lines(state, ctx)
            content_w = 68
        else:
            lines = self._build_game_lines(state, ctx)
            content_w = 68

        return self._compose_centered(lines, content_w, cols, rows, ctx.theme)

    def _box_chars(self, ascii_mode: bool) -> tuple[str, str, str, str, str, str]:
        if ascii_mode:
            return ("+", "+", "+", "+", "-", "|")
        return ("╔", "╗", "╚", "╝", "═", "║")

    def _thin_chars(self, ascii_mode: bool) -> tuple[str, str, str, str, str, str]:
        if ascii_mode:
            return ("+", "+", "+", "+", "-", "|")
        return ("┌", "┐", "└", "┘", "─", "│")

    def _make_box(
        self,
        title: str,
        body_lines: list[str],
        width: int,
        theme: Theme,
        ascii_mode: bool = False,
        accent_border: bool = False,
        double_border: bool = False,
    ) -> list[str]:
        tl, tr, bl, br, hz, vt = (
            self._box_chars(ascii_mode) if double_border else self._thin_chars(ascii_mode)
        )
        inner_w = width - 2
        b_col = fg(theme.border_accent if accent_border else theme.border)
        p_bg = bg(theme.bg_panel)
        t_col = fg(theme.accent)

        if title:
            label = f" {title} "
            rem = max(0, inner_w - len(label))
            left_h = rem // 2
            right_h = rem - left_h
            top = (
                f"{p_bg}{b_col}{tl}{hz * left_h}"
                f"{BOLD}{t_col}{label}{RESET}{p_bg}{b_col}{hz * right_h}{tr}{RESET}"
            )
        else:
            top = f"{p_bg}{b_col}{tl}{hz * inner_w}{tr}{RESET}"

        rows = [top]
        for line in body_lines:
            padded = pad_visible(line, inner_w, p_bg)
            rows.append(f"{p_bg}{b_col}{vt}{RESET}{p_bg}{padded}{p_bg}{b_col}{vt}{RESET}")
        rows.append(f"{p_bg}{b_col}{bl}{hz * inner_w}{br}{RESET}")
        return rows

    def _mini_piece_lines(
        self,
        kind: str | None,
        inner_w: int,
        theme: Theme,
        ascii_mode: bool,
        dimmed: bool = False,
    ) -> list[str]:
        """Render a 2-row centered preview of a tetromino."""
        p_bg = bg(theme.bg_panel)
        if kind is None:
            return [f"{p_bg}{' ' * inner_w}{RESET}", f"{p_bg}{' ' * inner_w}{RESET}"]

        cells = TETROMINO_SHAPES[kind][0]
        min_x = min(c[0] for c in cells)
        max_x = max(c[0] for c in cells)
        min_y = min(c[1] for c in cells)
        max_y = max(c[1] for c in cells)

        w_cells = max_x - min_x + 1
        h_cells = max_y - min_y + 1
        cell_set = {(cx - min_x, cy - min_y) for cx, cy in cells}

        out: list[str] = []
        for r in range(2):
            if r >= h_cells:
                out.append(f"{p_bg}{' ' * inner_w}{RESET}")
                continue
            row_str = ""
            for c in range(w_cells):
                if (c, r) in cell_set:
                    if dimmed:
                        row_str += f"{p_bg}{fg(theme.text_dim)}{'[]' if ascii_mode else '░░'}{RESET}"
                    else:
                        row_str += theme.block_str(kind, ascii_mode=ascii_mode)
                else:
                    row_str += f"{p_bg}  {RESET}"
            out.append(center_visible(row_str, inner_w, p_bg))
        return out

    def _render_too_small(self, cols: int, rows: int, ctx: RenderContext) -> str:
        t = ctx.theme
        m_bg = bg(t.bg_main)
        msg1 = f"{BOLD}{fg(t.warning)}Terminal too small ({cols}x{rows}){RESET}"
        msg2 = f"{fg(t.text)}Please resize to at least {MIN_COLS}x{MIN_ROWS}{RESET}"
        msg3 = f"{fg(t.text_dim)}Press Q to quit{RESET}"
        lines = [msg1, "", msg2, msg3]
        return self._compose_centered(lines, min(cols, 42), cols, rows, t)

    def _compose_centered(
        self,
        lines: list[str],
        content_w: int,
        cols: int,
        rows: int,
        theme: Theme,
    ) -> str:
        m_bg = bg(theme.bg_main)
        pad_top = max(0, (rows - len(lines)) // 2)
        pad_left = max(0, (cols - content_w) // 2)
        left_spaces = f"{m_bg}{' ' * pad_left}"
        blank_line = f"{m_bg}{' ' * cols}{RESET}"

        frame_lines: list[str] = []
        for _ in range(pad_top):
            frame_lines.append(blank_line)

        for line in lines:
            vlen = visible_len(line)
            right_pad = max(0, cols - pad_left - vlen)
            frame_lines.append(f"{left_spaces}{line}{m_bg}{' ' * right_pad}{RESET}")

        while len(frame_lines) < rows:
            frame_lines.append(blank_line)

        return "\r\n".join(frame_lines[:rows])

    # ------------------------------------------------------------------
    # Title Screen
    # ------------------------------------------------------------------
    def _build_title_lines(self, state: GameState, ctx: RenderContext) -> list[str]:
        t = ctx.theme
        m_bg = bg(t.bg_main)
        p_bg = bg(t.bg_panel)
        width = 68

        lines: list[str] = []

        # Colorful pixel-block TETRIS banner (5 rows)
        for row_idx in range(5):
            parts: list[str] = []
            for piece_kind, glyph_rows in _LOGO_LETTERS:
                color = t.pieces[piece_kind]
                row_txt = glyph_rows[row_idx]
                if ctx.ascii_mode:
                    rendered = "".join("##" if ch == "█" else "  " for ch in row_txt)
                else:
                    rendered = "".join("██" if ch == "█" else "  " for ch in row_txt)
                parts.append(f"{m_bg}{BOLD}{fg(color)}{rendered}{RESET}")
            banner_row = f"{m_bg}  ".join(parts)
            lines.append(center_visible(banner_row, width, m_bg))

        subtitle = f"{fg(t.text_dim)}8-Bit Chiptune · TrueColor · Classic & Modern Rules{RESET}"
        lines.append(center_visible(subtitle, width, m_bg))
        lines.append(f"{m_bg}{' ' * width}{RESET}")

        # Left column: Mode & Settings selector (width 38)
        # Right column: High Scores for selected mode (width 28)
        left_w = 38
        right_w = 28

        mode_body: list[str] = []
        in_settings = ctx.menu_step == 1
        for mode in MODE_ORDER:
            selected = mode == state.mode
            label = MODE_LABELS[mode]
            if selected:
                if in_settings:
                    marker = "*" if ctx.ascii_mode else "✓"
                    row = f" {BOLD}{fg(t.text)}{marker} {label}{RESET}"
                else:
                    marker = ">" if ctx.ascii_mode else "▶"
                    row = f" {BOLD}{fg(t.accent)}{marker} {label}{RESET}"
            else:
                row = f" {fg(t.text_dim)}  {label}{RESET}"
            mode_body.append(row)

        mode_body.append(f"{p_bg}{' ' * (left_w - 2)}{RESET}")
        desc = MODE_DESCRIPTIONS[state.mode]
        # Wrap description nicely to fit inner width (36)
        desc_line1 = desc[:34]
        desc_line2 = desc[34:68].strip()
        mode_body.append(f" {fg(t.text_dim)}{desc_line1}{RESET}")
        mode_body.append(f" {fg(t.text_dim)}{desc_line2}{RESET}")
        mode_body.append(f"{p_bg}{' ' * (left_w - 2)}{RESET}")

        # Start Level selector row (settings row 0)
        lvl_focus = in_settings and ctx.menu_row == 0
        lvl_arrow = (">" if ctx.ascii_mode else "▶") if lvl_focus else " "
        lvl_col = fg(t.accent) if lvl_focus else (fg(t.text) if in_settings else fg(t.text_dim))
        lvl_val = (
            f"◄ {state.start_level:2d} ►" if not ctx.ascii_mode else f"< {state.start_level:2d} >"
        )
        lvl_val_col = fg(t.accent) if in_settings else fg(t.text_dim)
        mode_body.append(
            f" {BOLD if lvl_focus else ''}{lvl_col}{lvl_arrow} Start Level:  {lvl_val_col}{lvl_val}{RESET}"
        )

        # Hard Drop toggle row (settings row 1)
        hd_focus = in_settings and ctx.menu_row == 1
        hd_arrow = (">" if ctx.ascii_mode else "▶") if hd_focus else " "
        hd_col = fg(t.accent) if hd_focus else (fg(t.text) if in_settings else fg(t.text_dim))
        hd_val = "ON" if state.hard_drop_enabled else "OFF (Space=Enter)"
        hd_val_col = (
            (fg(t.accent) if state.hard_drop_enabled else fg(t.text))
            if in_settings
            else fg(t.text_dim)
        )
        mode_body.append(
            f" {BOLD if hd_focus else ''}{hd_col}{hd_arrow} Hard Drop[H]: {hd_val_col}{hd_val}{RESET}"
        )

        # Theme row (settings row 2)
        thm_focus = in_settings and ctx.menu_row == 2
        thm_arrow = (">" if ctx.ascii_mode else "▶") if thm_focus else " "
        thm_col = fg(t.accent) if thm_focus else (fg(t.text) if in_settings else fg(t.text_dim))
        thm_val_col = fg(t.accent) if thm_focus else (fg(t.text) if in_settings else fg(t.text_dim))
        mode_body.append(
            f" {BOLD if thm_focus else ''}{thm_col}{thm_arrow} Theme [T]:    {thm_val_col}{t.name}{RESET}"
        )

        # Audio row
        bgm_txt = "ON" if ctx.music_enabled else "OFF"
        sfx_txt = "ON" if ctx.sfx_enabled else "OFF"
        if not ctx.audio_available:
            audio_line = f"   {p_bg}{fg(t.text_dim)}Audio: Unavailable{RESET}"
        else:
            bgm_col = fg(t.accent) if ctx.music_enabled else fg(t.text_dim)
            sfx_col = fg(t.accent) if ctx.sfx_enabled else fg(t.text_dim)
            audio_line = (
                f"   {p_bg}{fg(t.text_dim)}Music[M]:{bgm_col}{bgm_txt}  "
                f"{fg(t.text_dim)}SFX[N]:{sfx_col}{sfx_txt}{RESET}"
            )
        mode_body.append(audio_line)

        box_title = "STEP 2/2 · SETTINGS" if in_settings else "STEP 1/2 · MODE"
        left_box = self._make_box(
            box_title,
            mode_body,
            left_w,
            t,
            ascii_mode=ctx.ascii_mode,
            accent_border=True,
            double_border=True,
        )

        # Right box: High scores for currently selected mode (match height of left_box)
        scores = ctx.high_scores or []
        score_body: list[str] = [
            f" {BOLD}{fg(t.text)}{MODE_LABELS[state.mode][:24]}{RESET}",
            f" {fg(t.text_dim)}{'-' * 24}{RESET}",
        ]
        if not scores:
            score_body.append(f" {fg(t.text_dim)}No records yet.{RESET}")
            score_body.append(f" {fg(t.text_dim)}Play a round to set one!{RESET}")
        else:
            for idx, entry in enumerate(scores[:5], start=1):
                rank_col = fg(t.accent) if idx == 1 else fg(t.text_dim)
                if state.mode == GameMode.SPRINT:
                    val_str = f"{format_time(entry.elapsed):>8}  {entry.score:>6,}"
                else:
                    val_str = f"{entry.score:>8,}  L{entry.level:<2} {entry.lines:>3}L"
                score_body.append(f" {p_bg}{rank_col}#{idx} {fg(t.text)}{val_str}{RESET}")

        while len(score_body) < len(mode_body):
            score_body.append(f"{p_bg}{' ' * (right_w - 2)}{RESET}")

        right_box = self._make_box(
            "HIGH SCORES",
            score_body,
            right_w,
            t,
            ascii_mode=ctx.ascii_mode,
            double_border=False,
        )

        for l_row, r_row in zip(left_box, right_box):
            lines.append(f"{l_row}{m_bg}  {RESET}{r_row}")

        lines.append(f"{m_bg}{' ' * width}{RESET}")

        # Pulsing Start / Next-step prompt
        pulse = int(ctx.anim_tick * 2.5) % 2 == 0
        start_col = fg(brighten(t.accent, 30) if pulse else t.accent)
        if in_settings:
            prompt = f"{BOLD}{start_col}[ PRESS ENTER TO START GAME ]{RESET}"
            help_bar = (
                f"{fg(t.text_dim)}↑/↓ Option · ←/→ Dial · Enter Start · Esc Back · M/N Audio · Q Quit{RESET}"
            )
        else:
            prompt = f"{BOLD}{start_col}[ PRESS ENTER FOR SETTINGS ]{RESET}"
            help_bar = (
                f"{fg(t.text_dim)}↑/↓ Choose Mode · Enter Next · T Theme · M Music · N SFX · Q Quit{RESET}"
            )
        lines.append(center_visible(prompt, width, m_bg))
        lines.append(center_visible(help_bar, width, m_bg))
        return lines

    # ------------------------------------------------------------------
    # Active Gameplay + Pause / End Overlays
    # ------------------------------------------------------------------
    def _build_game_lines(self, state: GameState, ctx: RenderContext) -> list[str]:
        t = ctx.theme
        m_bg = bg(t.bg_main)
        width = 68

        # Row 0: Compact Header (strictly <= 68 visible cols across all modes/themes)
        mode_badge = (
            f"{m_bg}{BOLD}{fg(t.accent)}TETRIS{RESET}{m_bg} "
            f"{fg(t.text_dim)}· {fg(t.text)}{MODE_LABELS[state.mode]}{RESET}"
        )
        bgm_st = "ON" if ctx.music_enabled else "OFF"
        sfx_st = "ON" if ctx.sfx_enabled else "OFF"
        status_right = (
            f"{m_bg}{fg(t.text_dim)}[{fg(t.text)}{t.name}{fg(t.text_dim)}] "
            f"BGM:{fg(t.accent if ctx.music_enabled else t.text_dim)}{bgm_st} "
            f"{fg(t.text_dim)}SFX:{fg(t.accent if ctx.sfx_enabled else t.text_dim)}{sfx_st}{RESET}"
        )
        gap = max(1, width - visible_len(mode_badge) - visible_len(status_right))
        header = f"{m_bg}{mode_badge}{m_bg}{' ' * gap}{status_right}{RESET}"

        left_col = self._build_left_panel(state, ctx)     # 20 wide x 22 tall
        center_col = self._build_playfield(state, ctx)    # 22 wide x 22 tall
        right_col = self._build_right_panel(state, ctx)   # 22 wide x 22 tall

        lines = [header]
        for l_row, c_row, r_row in zip(left_col, center_col, right_col):
            lines.append(f"{l_row}{m_bg}  {RESET}{c_row}{m_bg}  {RESET}{r_row}")

        # Bottom row: Callout or quick key hint (strictly <= 68 visible cols)
        if state.callout is not None:
            sub = f"  {fg(t.text)}{state.callout.subtitle}" if state.callout.subtitle else ""
            banner = f"{BOLD}{fg(t.accent)}★ {state.callout.title}{sub}{RESET}"
            lines.append(center_visible(banner, width, m_bg))
        else:
            ghost_st = "ON" if state.ghost_enabled else "OFF"
            hint = (
                f"{fg(t.text_dim)}[P]Pause [R]Reset [T]Theme "
                f"[G]Ghost:{ghost_st} [M]BGM [N]SFX [Q]Menu{RESET}"
            )
            lines.append(center_visible(hint, width, m_bg))

        return lines

    def _build_left_panel(self, state: GameState, ctx: RenderContext) -> list[str]:
        t = ctx.theme
        w = 20
        inner = w - 2
        p_bg = bg(t.bg_panel)
        m_bg = bg(t.bg_main)

        # Top Box (6 rows tall)
        if state.rules.allow_hold:
            preview = self._mini_piece_lines(
                state.hold_kind,
                inner,
                t,
                ctx.ascii_mode,
                dimmed=state.hold_used,
            )
            hold_body = [
                f"{p_bg}{' ' * inner}{RESET}",
                preview[0],
                preview[1],
                f"{p_bg}{' ' * inner}{RESET}",
            ]
            top_box = self._make_box(
                "HOLD [C]",
                hold_body,
                w,
                t,
                ascii_mode=ctx.ascii_mode,
                accent_border=(state.hold_kind is not None and not state.hold_used),
            )
        else:
            hd_status = "ON" if state.hard_drop_enabled else "OFF"
            classic_body = [
                center_visible(f"{BOLD}{fg(t.accent)}OLD SCHOOL{RESET}", inner, p_bg),
                center_visible(f"{fg(t.text_dim)}NES RNG & Score{RESET}", inner, p_bg),
                center_visible(f"{fg(t.text_dim)}No Hold / Kicks{RESET}", inner, p_bg),
                center_visible(f"{fg(t.text)}Hard Drop: {hd_status}{RESET}", inner, p_bg),
            ]
            top_box = self._make_box(
                "CLASSIC",
                classic_body,
                w,
                t,
                ascii_mode=ctx.ascii_mode,
                accent_border=True,
            )

        # Stats Box (15 rows tall -> 13 inner lines)
        best_val = "---"
        if ctx.best_entry is not None:
            if state.mode == GameMode.SPRINT:
                best_val = format_time(ctx.best_entry.elapsed)
            else:
                best_val = f"{ctx.best_entry.score:,}"

        rem_lines = state.remaining_lines()
        rem_time = state.remaining_time()

        lines_label = "LEFT" if rem_lines is not None else "LINES"
        lines_val = str(rem_lines if rem_lines is not None else state.lines)
        time_label = "CLOCK" if rem_time is not None else "TIME"
        time_val = (
            format_clock_short(rem_time)
            if rem_time is not None
            else format_clock_short(state.elapsed)
        )

        stats_body = [
            f" {fg(t.text_dim)}SCORE{RESET}",
            f" {BOLD}{fg(t.accent)}{state.score:>16,}{RESET}",
            f" {fg(t.text_dim)}BEST{RESET}",
            f" {fg(t.text)}{best_val:>16}{RESET}",
            f"{p_bg}{' ' * inner}{RESET}",
            f" {fg(t.text_dim)}LEVEL{fg(t.text)}{state.level:>11}{RESET}",
            f" {fg(t.text_dim)}{lines_label:<6}{fg(t.text)}{lines_val:>10}{RESET}",
            f" {fg(t.text_dim)}{time_label:<6}{fg(t.text)}{time_val:>10}{RESET}",
            f" {fg(t.text_dim)}PIECES{fg(t.text)}{state.pieces_placed:>10}{RESET}",
            f"{p_bg}{' ' * inner}{RESET}",
        ]

        if not state.rules.classic_scoring:
            b2b_str = f"{BOLD}{fg(t.accent)}ACTIVE{RESET}" if state.back_to_back else f"{fg(t.text_dim)}---{RESET}"
            combo_str = (
                f"{BOLD}{fg(t.accent)}x{state.combo}{RESET}"
                if state.combo > 0
                else f"{fg(t.text_dim)}---{RESET}"
            )
            stats_body.append(f" {fg(t.text_dim)}B2B:   {b2b_str}")
            stats_body.append(f" {fg(t.text_dim)}COMBO: {combo_str}")
            stats_body.append(f"{p_bg}{' ' * inner}{RESET}")
        else:
            ghost_label = "ON" if state.ghost_enabled else "OFF"
            stats_body.append(f" {fg(t.text_dim)}GHOST [G]: {fg(t.text)}{ghost_label}{RESET}")
            stats_body.append(f" {fg(t.text_dim)}RULES: {fg(t.accent)}CLASSIC{RESET}")
            stats_body.append(f"{p_bg}{' ' * inner}{RESET}")

        stats_box = self._make_box(
            "STATS",
            stats_body[:13],
            w,
            t,
            ascii_mode=ctx.ascii_mode,
        )

        return top_box + [f"{m_bg}{' ' * w}{RESET}"] + stats_box

    def _build_right_panel(self, state: GameState, ctx: RenderContext) -> list[str]:
        t = ctx.theme
        w = 22
        inner = w - 2
        p_bg = bg(t.bg_panel)
        m_bg = bg(t.bg_main)

        queue = state.next_queue()
        if state.rules.next_queue_size == 1:
            # Classic mode: spacious single Next box (6 rows) + spacious Controls box (15 rows)
            first = queue[0] if queue else None
            preview = self._mini_piece_lines(first, inner, t, ctx.ascii_mode)
            next_body = [
                f"{p_bg}{' ' * inner}{RESET}",
                preview[0],
                preview[1],
                f"{p_bg}{' ' * inner}{RESET}",
            ]
            next_box = self._make_box(
                "NEXT",
                next_body,
                w,
                t,
                ascii_mode=ctx.ascii_mode,
                accent_border=True,
            )
            hd_line = (
                f" {fg(t.accent)}Space{fg(t.text)}    Hard Drop{RESET}"
                if state.hard_drop_enabled
                else f" {fg(t.accent)}Space{fg(t.text_dim)}    Enter Key{RESET}"
            )
            hd_state = "ON " if state.hard_drop_enabled else "OFF"
            ctrl_body = [
                f" {fg(t.accent)}←/→ A/D{fg(t.text)}  Move{RESET}",
                f" {fg(t.accent)}↓ / S{fg(t.text)}    Soft Drop{RESET}",
                hd_line,
                f" {fg(t.accent)}↑/W/X{fg(t.text)}    Rotate CW{RESET}",
                f" {fg(t.accent)}Z{fg(t.text)}       Rotate CCW{RESET}",
                f"{p_bg}{' ' * inner}{RESET}",
                f" {fg(t.accent)}H{fg(t.text)}        HDrop:{hd_state}{RESET}",
                f" {fg(t.accent)}G / T{fg(t.text)}    Ghost/Thm{RESET}",
                f" {fg(t.accent)}M / N{fg(t.text)}    Music/SFX{RESET}",
                f" {fg(t.accent)}P / R{fg(t.text)}    Pause/Rst{RESET}",
                f" {fg(t.accent)}Esc / Q{fg(t.text)}  Title Menu{RESET}",
                f"{p_bg}{' ' * inner}{RESET}",
                center_visible(f"{fg(t.text_dim)}More modes in Menu{RESET}", inner, p_bg),
            ]
            ctrl_box = self._make_box("CONTROLS", ctrl_body, w, t, ascii_mode=ctx.ascii_mode)
            return next_box + [f"{m_bg}{' ' * w}{RESET}"] + ctrl_box

        # Modern mode: 4-piece Next queue (12 rows: 10 inner lines) + Controls (9 rows: 7 inner lines)
        next_body = []
        for idx, kind in enumerate(queue[:4]):
            preview = self._mini_piece_lines(kind, inner, t, ctx.ascii_mode)
            next_body.extend(preview)
            if idx == 0:
                next_body.append(
                    center_visible(f"{fg(t.border)}{'─' * (inner - 4)}{RESET}", inner, p_bg)
                )
        while len(next_body) < 10:
            next_body.append(f"{p_bg}{' ' * inner}{RESET}")

        next_box = self._make_box(
            "NEXT",
            next_body[:10],
            w,
            t,
            ascii_mode=ctx.ascii_mode,
            accent_border=True,
        )

        hd_line = (
            f" {fg(t.accent)}Space{fg(t.text)}    Hard Drop{RESET}"
            if state.hard_drop_enabled
            else f" {fg(t.accent)}Space{fg(t.text_dim)}    Enter Key{RESET}"
        )
        ctrl_body = [
            f" {fg(t.accent)}←/→ A/D{fg(t.text)}  Move{RESET}",
            f" {fg(t.accent)}↓ / S{fg(t.text)}    Soft Drop{RESET}",
            hd_line,
            f" {fg(t.accent)}↑/X Z/E{fg(t.text)}  Rotate{RESET}",
            f" {fg(t.accent)}C / Tab{fg(t.text)}  Hold{RESET}",
            f" {fg(t.accent)}H/G/T{fg(t.text)}    HD/Gh/Thm{RESET}",
            f" {fg(t.accent)}M/N P/Q{fg(t.text)}  Aud/Pause{RESET}",
        ]
        ctrl_box = self._make_box("CONTROLS", ctrl_body, w, t, ascii_mode=ctx.ascii_mode)
        return next_box + [f"{m_bg}{' ' * w}{RESET}"] + ctrl_box

    def _build_playfield(self, state: GameState, ctx: RenderContext) -> list[str]:
        t = ctx.theme
        tl, tr, bl, br, hz, vt = self._box_chars(ctx.ascii_mode)
        b_col = fg(t.border_accent)
        board_bg = bg(t.bg_board)
        inner_w = BOARD_WIDTH * 2  # 20 chars

        active_cells: dict[tuple[int, int], str] = {}
        ghost_cells: dict[tuple[int, int], str] = {}

        if state.active is not None:
            gy = state.ghost_y()
            if gy is not None:
                dy = gy - state.active.y
                for gx, g_row in state.active.cells(dy=dy):
                    ghost_cells[(gx, g_row)] = state.active.kind
            for ax, a_row in state.active.cells():
                active_cells[(ax, a_row)] = state.active.kind

        clearing_set = set(state.clearing_rows)
        flash_phase = int(ctx.anim_tick * 24) % 2 == 0

        rows: list[str] = [f"{board_bg}{b_col}{tl}{hz * inner_w}{tr}{RESET}"]

        for vis_r in range(VISIBLE_HEIGHT):
            grid_r = BUFFER_HEIGHT + vis_r
            row_cells: list[str] = []
            if grid_r in clearing_set:
                cell_str = t.flash_cell_str(flash_phase, ascii_mode=ctx.ascii_mode)
                row_cells = [cell_str] * BOARD_WIDTH
            else:
                for col in range(BOARD_WIDTH):
                    coord = (col, grid_r)
                    if coord in active_cells:
                        row_cells.append(t.block_str(active_cells[coord], ascii_mode=ctx.ascii_mode))
                    elif state.board.grid[grid_r][col] is not None:
                        kind = state.board.grid[grid_r][col]
                        assert kind is not None
                        row_cells.append(t.block_str(kind, ascii_mode=ctx.ascii_mode))
                    elif coord in ghost_cells:
                        row_cells.append(t.ghost_str(ghost_cells[coord], ascii_mode=ctx.ascii_mode))
                    else:
                        row_cells.append(t.empty_cell_str(ascii_mode=ctx.ascii_mode))
            rows.append(f"{board_bg}{b_col}{vt}{RESET}{''.join(row_cells)}{board_bg}{b_col}{vt}{RESET}")

        rows.append(f"{board_bg}{b_col}{bl}{hz * inner_w}{br}{RESET}")

        # Apply Pause / Game Over / Victory centered overlay inside the playfield.
        if state.screen in (GameScreen.PAUSED, GameScreen.GAME_OVER, GameScreen.VICTORY):
            rows = self._apply_overlay(rows, state, ctx)

        return rows

    def _apply_overlay(
        self,
        playfield_rows: list[str],
        state: GameState,
        ctx: RenderContext,
    ) -> list[str]:
        t = ctx.theme
        p_bg = bg(t.bg_panel)
        b_col = fg(t.border_accent)
        _, _, _, _, _, vt = self._box_chars(ctx.ascii_mode)
        inner_w = BOARD_WIDTH * 2  # 20

        if state.screen == GameScreen.PAUSED:
            overlay_lines = [
                f"{BOLD}{fg(t.accent)}PAUSED{RESET}",
                "",
                f"{fg(t.text)}[P] Resume{RESET}",
                f"{fg(t.text)}[R] Restart{RESET}",
                f"{fg(t.text)}[Q] Title Menu{RESET}",
            ]
        elif state.screen == GameScreen.VICTORY:
            rec = f"{BOLD}{fg(t.accent)}★ NEW RECORD! ★{RESET}" if state.is_new_record else ""
            stat = (
                f"{fg(t.text)}Time: {format_time(state.elapsed)}{RESET}"
                if state.mode == GameMode.SPRINT
                else f"{fg(t.text)}Score: {state.score:,}{RESET}"
            )
            overlay_lines = [
                f"{BOLD}{fg(t.accent)}VICTORY!{RESET}",
                rec,
                stat,
                f"{fg(t.text_dim)}Lines: {state.lines}{RESET}",
                "",
                f"{fg(t.text)}[R / Enter] Again{RESET}",
                f"{fg(t.text)}[Q] Title Menu{RESET}",
            ]
        else:
            rec = f"{BOLD}{fg(t.accent)}★ NEW RECORD! ★{RESET}" if state.is_new_record else ""
            overlay_lines = [
                f"{BOLD}{fg(t.warning)}GAME OVER{RESET}",
                rec,
                f"{fg(t.text)}Score: {state.score:,}{RESET}",
                f"{fg(t.text_dim)}Lines: {state.lines}  Lv {state.level}{RESET}",
                "",
                f"{fg(t.text)}[R / Enter] Retry{RESET}",
                f"{fg(t.text)}[Q] Title Menu{RESET}",
            ]

        overlay_lines = [ln for ln in overlay_lines if ln != "" or True]
        box_h = len(overlay_lines) + 2
        start_row = max(1, (len(playfield_rows) - box_h) // 2)

        tl, tr, bl, br, hz, ovt = self._thin_chars(ctx.ascii_mode)
        ov_inner = inner_w - 2  # 18 inside modal box
        styled_modal = [f"{p_bg}{b_col}{tl}{hz * ov_inner}{tr}{RESET}"]
        for ln in overlay_lines:
            styled_modal.append(
                f"{p_bg}{b_col}{ovt}{RESET}{center_visible(ln, ov_inner, p_bg)}{p_bg}{b_col}{ovt}{RESET}"
            )
        styled_modal.append(f"{p_bg}{b_col}{bl}{hz * ov_inner}{br}{RESET}")

        out = list(playfield_rows)
        board_bg = bg(t.bg_board)
        for idx, modal_line in enumerate(styled_modal):
            target = start_row + idx
            if 1 <= target < len(out) - 1:
                out[target] = f"{board_bg}{b_col}{vt}{RESET}{modal_line}{board_bg}{b_col}{vt}{RESET}"
        return out
