"""Core Tetris game state machine supporting Classic (old rules) and Modern modes."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .board import Board
from .constants import (
    CALLOUT_DURATION_SECONDS,
    CLASSIC_LINE_SCORES,
    LINE_CLEAR_ANIM_SECONDS,
    LOCK_DELAY_SECONDS,
    MAX_LOCK_RESETS,
    MODERN_LINE_SCORES,
    MODERN_TSPIN_MINI_SCORES,
    MODERN_TSPIN_SCORES,
    PERFECT_CLEAR_SCORES,
    SPRINT_TARGET_LINES,
    ULTRA_DURATION_SECONDS,
    GameMode,
    RulesConfig,
    gravity_interval,
    rules_for_mode,
)
from .pieces import (
    ClassicRandomizer,
    Piece,
    PieceRandomizer,
    SevenBagRandomizer,
    detect_tspin,
    spawn_piece,
    try_rotate,
)


class GameScreen(str, Enum):
    TITLE = "title"
    PLAYING = "playing"
    PAUSED = "paused"
    GAME_OVER = "game_over"
    VICTORY = "victory"


@dataclass
class Callout:
    """Temporary floating text callout displayed near the playfield."""

    title: str
    subtitle: str = ""
    remaining: float = CALLOUT_DURATION_SECONDS


@dataclass
class GameState:
    """Complete simulation state for Terminal Tetris."""

    mode: GameMode = GameMode.CLASSIC
    start_level: int = 0
    screen: GameScreen = GameScreen.TITLE
    rules: RulesConfig = field(init=False)
    board: Board = field(default_factory=Board)
    randomizer: PieceRandomizer = field(init=False)
    active: Piece | None = None
    hold_kind: str | None = None
    hold_used: bool = False
    ghost_enabled: bool = False
    hard_drop_enabled: bool = True

    score: int = 0
    lines: int = 0
    level: int = 0
    pieces_placed: int = 0
    elapsed: float = 0.0
    combo: int = -1
    back_to_back: bool = False
    is_new_record: bool = False

    gravity_timer: float = 0.0
    lock_timer: float = 0.0
    lock_resets: int = 0
    grounded: bool = False

    clearing_rows: list[int] = field(default_factory=list)
    clear_anim_timer: float = 0.0
    pending_tspin: str | None = None

    callout: Callout | None = None
    sound_events: list[str] = field(default_factory=list)
    _seed: int | None = None

    def __post_init__(self) -> None:
        self.rules = rules_for_mode(self.mode)
        self.start_level = max(
            self.rules.min_level,
            min(self.start_level, self.rules.max_start_level),
        )
        self.level = self.start_level
        self.ghost_enabled = self.rules.default_ghost
        self.randomizer = self._create_randomizer()

    def _create_randomizer(self) -> PieceRandomizer:
        if self.rules.use_7bag:
            return SevenBagRandomizer(seed=self._seed)
        return ClassicRandomizer(seed=self._seed)

    def configure_mode(self, mode: GameMode, start_level: int | None = None) -> None:
        """Select a game mode from the title menu and update defaults."""
        self.mode = mode
        self.rules = rules_for_mode(mode)
        if start_level is None:
            self.start_level = self.rules.min_level
        else:
            self.start_level = max(
                self.rules.min_level,
                min(start_level, self.rules.max_start_level),
            )
        self.level = self.start_level
        self.ghost_enabled = self.rules.default_ghost

    def start_game(self, seed: int | None = None) -> None:
        """Reset playfield and begin a new session in the configured mode."""
        if seed is not None:
            self._seed = seed
        self.rules = rules_for_mode(self.mode)
        self.board.reset()
        self.randomizer = self._create_randomizer()
        self.active = None
        self.hold_kind = None
        self.hold_used = False
        self.ghost_enabled = self.rules.default_ghost

        self.score = 0
        self.lines = 0
        self.level = max(
            self.rules.min_level,
            min(self.start_level, self.rules.max_start_level),
        )
        self.pieces_placed = 0
        self.elapsed = 0.0
        self.combo = -1
        self.back_to_back = False
        self.is_new_record = False

        self.gravity_timer = 0.0
        self.lock_timer = 0.0
        self.lock_resets = 0
        self.grounded = False
        self.clearing_rows = []
        self.clear_anim_timer = 0.0
        self.pending_tspin = None
        self.callout = None
        self.sound_events.clear()

        self.screen = GameScreen.PLAYING
        self._spawn_next()

    def toggle_pause(self) -> None:
        if self.screen == GameScreen.PLAYING:
            self.screen = GameScreen.PAUSED
            self.emit_sound("pause")
        elif self.screen == GameScreen.PAUSED:
            self.screen = GameScreen.PLAYING
            self.emit_sound("pause")

    def toggle_ghost(self) -> None:
        self.ghost_enabled = not self.ghost_enabled
        self.emit_sound("menu_move")

    def toggle_hard_drop(self) -> bool:
        self.hard_drop_enabled = not self.hard_drop_enabled
        self.emit_sound("menu_move")
        return self.hard_drop_enabled

    def emit_sound(self, name: str) -> None:
        self.sound_events.append(name)

    def drain_sounds(self) -> list[str]:
        events = list(self.sound_events)
        self.sound_events.clear()
        return events

    def next_queue(self) -> list[str]:
        return self.randomizer.peek(self.rules.next_queue_size)

    def ghost_y(self) -> int | None:
        if not self.ghost_enabled or self.active is None:
            return None
        return self.board.ghost_y(self.active)

    def remaining_lines(self) -> int | None:
        if self.mode == GameMode.SPRINT:
            return max(0, SPRINT_TARGET_LINES - self.lines)
        return None

    def remaining_time(self) -> float | None:
        if self.mode == GameMode.ULTRA:
            return max(0.0, ULTRA_DURATION_SECONDS - self.elapsed)
        return None

    def _set_callout(self, title: str, subtitle: str = "") -> None:
        self.callout = Callout(
            title=title,
            subtitle=subtitle,
            remaining=CALLOUT_DURATION_SECONDS,
        )

    def _spawn_piece_kind(self, kind: str) -> None:
        piece = spawn_piece(kind)
        if not self.board.is_valid(piece):
            # Guideline fallback: try spawning one row higher inside the buffer.
            piece.y -= 1
            if not self.board.is_valid(piece):
                self.active = None
                self.screen = GameScreen.GAME_OVER
                self.emit_sound("game_over")
                return
        self.active = piece
        self.gravity_timer = 0.0
        self.lock_timer = 0.0
        self.lock_resets = 0
        self.grounded = not self.board.is_valid(piece, dy=1)

    def _spawn_next(self) -> None:
        self.hold_used = False
        self._spawn_piece_kind(self.randomizer.next_piece())

    def _on_active_moved_or_rotated(self) -> None:
        if self.active is None:
            return
        now_grounded = not self.board.is_valid(self.active, dy=1)
        if self.rules.use_lock_delay and (self.grounded or now_grounded):
            if self.lock_resets < MAX_LOCK_RESETS:
                self.lock_timer = 0.0
                self.lock_resets += 1
        self.grounded = now_grounded

    def move_horizontal(self, dx: int) -> bool:
        if self.screen != GameScreen.PLAYING or self.active is None or self.clearing_rows:
            return False
        if self.board.is_valid(self.active, dx=dx):
            self.active.x += dx
            self.active.last_action_was_rotation = False
            self._on_active_moved_or_rotated()
            self.emit_sound("move")
            return True
        return False

    def rotate(self, delta: int) -> bool:
        if self.screen != GameScreen.PLAYING or self.active is None or self.clearing_rows:
            return False
        if delta == 2 and not self.rules.allow_180_flip:
            return False
        if self.board.touches_locked_piece(self.active):
            return False
        if try_rotate(self.active, self.board, delta, use_srs=self.rules.use_srs_kicks):
            self._on_active_moved_or_rotated()
            self.emit_sound("rotate")
            return True
        return False

    def soft_drop(self) -> bool:
        if self.screen != GameScreen.PLAYING or self.active is None or self.clearing_rows:
            return False
        if self.board.is_valid(self.active, dy=1):
            self.active.y += 1
            self.active.last_action_was_rotation = False
            self.score += 1
            self.gravity_timer = 0.0
            self.grounded = not self.board.is_valid(self.active, dy=1)
            self.emit_sound("soft_drop")
            return True
        # In Classic mode, pressing down while grounded locks immediately on soft drop.
        if not self.rules.use_lock_delay:
            self._lock_active()
        return False

    def hard_drop(self) -> bool:
        if (
            self.screen != GameScreen.PLAYING
            or self.active is None
            or self.clearing_rows
            or not self.rules.allow_hard_drop
            or not self.hard_drop_enabled
        ):
            return False
        target_y = self.board.ghost_y(self.active)
        distance = target_y - self.active.y
        if distance > 0:
            self.active.y = target_y
            self.active.last_action_was_rotation = False
            self.score += distance * (1 if self.rules.classic_scoring else 2)
        self.emit_sound("hard_drop")
        self._lock_active(from_hard_drop=True)
        return True

    def hold_piece(self) -> bool:
        if (
            self.screen != GameScreen.PLAYING
            or self.active is None
            or self.clearing_rows
            or not self.rules.allow_hold
            or self.hold_used
        ):
            return False
        current_kind = self.active.kind
        self.hold_used = True
        self.emit_sound("hold")
        if self.hold_kind is None:
            self.hold_kind = current_kind
            self._spawn_piece_kind(self.randomizer.next_piece())
        else:
            swap_kind = self.hold_kind
            self.hold_kind = current_kind
            self._spawn_piece_kind(swap_kind)
        return True

    def _lock_active(self, from_hard_drop: bool = False) -> None:
        if self.active is None:
            return
        tspin = None if self.rules.classic_scoring else detect_tspin(self.active, self.board)
        self.board.lock_piece(self.active)
        self.pieces_placed += 1
        self.active = None
        self.grounded = False
        self.lock_timer = 0.0
        self.lock_resets = 0

        full_rows = self.board.find_full_rows()
        if full_rows:
            self.clearing_rows = full_rows
            self.clear_anim_timer = LINE_CLEAR_ANIM_SECONDS
            self.pending_tspin = tspin
            # Trigger impact sound immediately on clear.
            if tspin:
                self.emit_sound("tspin")
            elif len(full_rows) >= 4:
                self.emit_sound("tetris")
            else:
                self.emit_sound("line_clear")
        else:
            # Handle 0-line T-Spin bonus in Modern modes and reset combo.
            self.combo = -1
            if tspin and not self.rules.classic_scoring:
                table = MODERN_TSPIN_SCORES if tspin == "tspin" else MODERN_TSPIN_MINI_SCORES
                pts = table[0] * self.level
                self.score += pts
                label = "T-SPIN!" if tspin == "tspin" else "T-SPIN MINI!"
                self._set_callout(label, f"+{pts}")
                self.emit_sound("tspin")
            elif not from_hard_drop:
                self.emit_sound("lock")
            self._spawn_next()

    def _finish_line_clear(self) -> None:
        count = self.board.clear_rows(self.clearing_rows)
        tspin = self.pending_tspin
        self.clearing_rows = []
        self.pending_tspin = None

        old_level = self.level
        self.lines += count

        if self.rules.classic_scoring:
            base = CLASSIC_LINE_SCORES.get(count, 1200)
            pts = base * (self.level + 1)
            self.score += pts
            if count == 4:
                self._set_callout("TETRIS!", f"+{pts}")
            elif count == 3:
                self._set_callout("TRIPLE", f"+{pts}")
            elif count == 2:
                self._set_callout("DOUBLE", f"+{pts}")
        else:
            self.combo += 1
            is_difficult = count == 4 or (tspin is not None and count > 0)
            if tspin == "tspin":
                base = MODERN_TSPIN_SCORES.get(count, 1600)
            elif tspin == "mini":
                base = MODERN_TSPIN_MINI_SCORES.get(count, 400)
            else:
                base = MODERN_LINE_SCORES.get(count, 800)

            pts = base * self.level
            b2b_applied = False
            if is_difficult:
                if self.back_to_back:
                    pts = int(pts * 1.5)
                    b2b_applied = True
                self.back_to_back = True
            else:
                self.back_to_back = False

            combo_pts = 0
            if self.combo > 0:
                combo_pts = 50 * self.combo * self.level
                pts += combo_pts
                self.emit_sound("combo")

            perfect = self.board.is_empty()
            if perfect:
                pts += PERFECT_CLEAR_SCORES.get(count, 2000) * self.level

            self.score += pts

            names = {1: "SINGLE", 2: "DOUBLE", 3: "TRIPLE", 4: "TETRIS!"}
            if tspin == "tspin":
                title = f"T-SPIN {names.get(count, '')}!".strip()
            elif tspin == "mini":
                title = f"T-SPIN MINI {names.get(count, '')}".strip()
            else:
                title = names.get(count, "CLEAR")

            tags: list[str] = []
            if b2b_applied:
                tags.append("B2B")
            if self.combo > 0:
                tags.append(f"COMBO x{self.combo}")
            if perfect:
                tags.append("PERFECT CLEAR!")
            tags.append(f"+{pts}")
            self._set_callout(title, " · ".join(tags))

        # Level progression (Marathon & Classic increase every 10 lines).
        if self.mode in (GameMode.CLASSIC, GameMode.MARATHON):
            target_level = self.start_level + (self.lines // 10)
            if target_level > self.level:
                self.level = target_level
                self.emit_sound("level_up")
                if self.callout is None:
                    self._set_callout(f"LEVEL {self.level}!")

        # Check Sprint victory condition.
        if self.mode == GameMode.SPRINT and self.lines >= SPRINT_TARGET_LINES:
            self.screen = GameScreen.VICTORY
            self.emit_sound("victory")
            self._set_callout("40 LINES CLEARED!", f"{self.elapsed:.2f}s")
            return

        self._spawn_next()

    def tick(self, dt: float) -> None:
        """Advance simulation by `dt` seconds."""
        if self.callout is not None:
            self.callout.remaining -= dt
            if self.callout.remaining <= 0:
                self.callout = None

        if self.screen != GameScreen.PLAYING:
            return

        self.elapsed += dt

        # Check 2-Minute Ultra countdown completion.
        if self.mode == GameMode.ULTRA and self.elapsed >= ULTRA_DURATION_SECONDS:
            self.elapsed = ULTRA_DURATION_SECONDS
            self.screen = GameScreen.VICTORY
            self.emit_sound("victory")
            self._set_callout("TIME UP!", f"SCORE {self.score:,}")
            return

        # Line-clear flash animation phase.
        if self.clearing_rows:
            self.clear_anim_timer -= dt
            if self.clear_anim_timer <= 0:
                self._finish_line_clear()
            return

        if self.active is None:
            return

        # Gravity step.
        interval = gravity_interval(self.level, classic=self.rules.classic_scoring)
        self.gravity_timer += dt
        while self.gravity_timer >= interval and self.active is not None:
            self.gravity_timer -= interval
            if self.board.is_valid(self.active, dy=1):
                self.active.y += 1
                self.active.last_action_was_rotation = False
                self.grounded = not self.board.is_valid(self.active, dy=1)
                if not self.grounded:
                    self.lock_timer = 0.0
            else:
                self.grounded = True
                if not self.rules.use_lock_delay:
                    # Authentic Classic lock: locks on the gravity tick when resting.
                    self._lock_active()
                    return
                break

        # Modern lock delay countdown while grounded.
        if self.active is not None and self.rules.use_lock_delay:
            self.grounded = not self.board.is_valid(self.active, dy=1)
            if self.grounded:
                self.lock_timer += dt
                if self.lock_timer >= LOCK_DELAY_SECONDS:
                    self._lock_active()
            else:
                self.lock_timer = 0.0
