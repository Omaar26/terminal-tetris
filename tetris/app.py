"""Main 60 FPS application loop coordinating Input, GameState, Audio, Renderer, and Storage."""

from __future__ import annotations

import signal
import time

from .audio import AudioEngine
from .constants import MODE_ORDER, GameMode
from .game import GameScreen, GameState
from .input import Action, RawInput
from .renderer import RenderContext, Renderer, TerminalScreen
from .storage import Storage
from .themes import get_theme, next_theme_key


class TetrisApp:
    """Interactive terminal Tetris application."""

    TARGET_FPS = 60.0

    def __init__(
        self,
        mode: GameMode = GameMode.CLASSIC,
        theme_key: str | None = None,
        start_level: int | None = None,
        sound_enabled: bool = True,
        music_enabled: bool = True,
        hard_drop_enabled: bool | None = None,
        ascii_mode: bool = False,
        auto_start: bool = False,
        storage: Storage | None = None,
    ) -> None:
        self.storage = storage or Storage()

        saved_theme = str(self.storage.get_preference("theme", "classic"))
        self.theme_key = theme_key or saved_theme
        self.ascii_mode = ascii_mode

        saved_music = bool(self.storage.get_preference("music_enabled", True))
        saved_sfx = bool(self.storage.get_preference("sfx_enabled", True))
        saved_hard_drop = bool(self.storage.get_preference("hard_drop_enabled", True))

        self.audio = AudioEngine(
            music_enabled=(sound_enabled and music_enabled and saved_music),
            sfx_enabled=(sound_enabled and saved_sfx),
            backend="auto" if sound_enabled else None,
        )

        self.state = GameState(
            mode=mode,
            hard_drop_enabled=saved_hard_drop if hard_drop_enabled is None else hard_drop_enabled,
        )
        self.state.configure_mode(mode, start_level=start_level)

        self.renderer = Renderer()
        self.menu_step = 0  # 0=Select Mode, 1=Dial Settings
        self.menu_row = 0   # Settings cursor when menu_step==1: 0=Start Level, 1=Hard Drop, 2=Theme
        self._running = True
        self._resized = False
        self._recorded_run = False
        self._anim_tick = 0.0

        if auto_start:
            self._start_session()

    def _start_session(self) -> None:
        self.state.start_game()
        self._recorded_run = False
        self.audio.set_bgm_active(True, restart=True)

    def _return_to_title(self) -> None:
        self.state.screen = GameScreen.TITLE
        self.menu_step = 0
        self.audio.set_bgm_active(False)
        self.audio.play_sfx("menu_move")

    def _cycle_theme(self) -> None:
        self.theme_key = next_theme_key(self.theme_key)
        self.storage.set_preference("theme", self.theme_key)
        self.audio.play_sfx("menu_move")

    def _toggle_music(self) -> None:
        enabled = self.audio.toggle_music()
        self.storage.set_preference("music_enabled", enabled)
        if self.state.screen == GameScreen.PLAYING:
            self.audio.set_bgm_active(enabled)

    def _toggle_sfx(self) -> None:
        enabled = self.audio.toggle_sfx()
        self.storage.set_preference("sfx_enabled", enabled)
        if enabled:
            self.audio.play_sfx("menu_move")

    def _toggle_hard_drop(self) -> None:
        enabled = self.state.toggle_hard_drop()
        self.storage.set_preference("hard_drop_enabled", enabled)

    def _handle_title_action(self, action: Action) -> None:
        if action == Action.QUIT:
            self._running = False
            return
        if action == Action.BACK:
            if self.menu_step == 1:
                self.menu_step = 0
                self.audio.play_sfx("menu_move")
            else:
                self._running = False
            return
        if action in (Action.CONFIRM, Action.HARD_DROP):
            self.audio.play_sfx("menu_select")
            if self.menu_step == 0:
                self.menu_step = 1
                self.menu_row = 0
            else:
                self._start_session()
            return
        if action == Action.TOGGLE_HARD_DROP:
            self._toggle_hard_drop()
            return
        if action == Action.CYCLE_THEME:
            self._cycle_theme()
            return
        if action == Action.TOGGLE_MUSIC:
            self._toggle_music()
            return
        if action == Action.TOGGLE_SFX:
            self._toggle_sfx()
            return

        if self.menu_step == 0:
            # Step 1: Choose game mode
            if action in (Action.UP, Action.LEFT):
                idx = (MODE_ORDER.index(self.state.mode) - 1) % len(MODE_ORDER)
                self.state.configure_mode(MODE_ORDER[idx])
                self.audio.play_sfx("menu_move")
            elif action in (Action.DOWN, Action.RIGHT):
                idx = (MODE_ORDER.index(self.state.mode) + 1) % len(MODE_ORDER)
                self.state.configure_mode(MODE_ORDER[idx])
                self.audio.play_sfx("menu_move")
            return

        # Step 2: Dial settings (0=Start Level, 1=Hard Drop, 2=Theme)
        if action == Action.UP:
            self.menu_row = (self.menu_row - 1) % 3
            self.audio.play_sfx("menu_move")
        elif action == Action.DOWN:
            self.menu_row = (self.menu_row + 1) % 3
            self.audio.play_sfx("menu_move")
        elif action in (Action.LEFT, Action.RIGHT):
            delta = -1 if action == Action.LEFT else 1
            if self.menu_row == 0:
                new_lvl = self.state.start_level + delta
                self.state.configure_mode(self.state.mode, start_level=new_lvl)
                self.audio.play_sfx("menu_move")
            elif self.menu_row == 1:
                self._toggle_hard_drop()
            elif self.menu_row == 2:
                self._cycle_theme()

    def _handle_playing_action(self, action: Action) -> None:
        if action == Action.LEFT:
            self.state.move_horizontal(-1)
        elif action == Action.RIGHT:
            self.state.move_horizontal(1)
        elif action == Action.DOWN:
            self.state.soft_drop()
        elif action == Action.HARD_DROP:
            self.state.hard_drop()
        elif action in (Action.UP, Action.ROTATE_CW):
            self.state.rotate(1)
        elif action == Action.ROTATE_CCW:
            self.state.rotate(-1)
        elif action == Action.ROTATE_180:
            self.state.rotate(2)
        elif action == Action.HOLD:
            self.state.hold_piece()
        elif action == Action.PAUSE:
            self.state.toggle_pause()
            self.audio.set_bgm_active(self.state.screen == GameScreen.PLAYING)
        elif action == Action.TOGGLE_GHOST:
            self.state.toggle_ghost()
        elif action == Action.TOGGLE_HARD_DROP:
            self._toggle_hard_drop()
        elif action == Action.CYCLE_THEME:
            self._cycle_theme()
        elif action == Action.TOGGLE_MUSIC:
            self._toggle_music()
        elif action == Action.TOGGLE_SFX:
            self._toggle_sfx()
        elif action == Action.RESTART:
            self._start_session()
        elif action in (Action.BACK, Action.QUIT):
            self._return_to_title()

    def _handle_paused_action(self, action: Action) -> None:
        if action in (Action.PAUSE, Action.CONFIRM):
            self.state.toggle_pause()
            self.audio.set_bgm_active(True)
        elif action == Action.RESTART:
            self._start_session()
        elif action == Action.TOGGLE_HARD_DROP:
            self._toggle_hard_drop()
        elif action == Action.CYCLE_THEME:
            self._cycle_theme()
        elif action == Action.TOGGLE_MUSIC:
            self._toggle_music()
        elif action == Action.TOGGLE_SFX:
            self._toggle_sfx()
        elif action in (Action.BACK, Action.QUIT):
            self._return_to_title()

    def _handle_end_action(self, action: Action) -> None:
        if action in (Action.RESTART, Action.CONFIRM, Action.HARD_DROP):
            self.audio.play_sfx("menu_select")
            self._start_session()
        elif action == Action.TOGGLE_HARD_DROP:
            self._toggle_hard_drop()
        elif action == Action.CYCLE_THEME:
            self._cycle_theme()
        elif action == Action.TOGGLE_MUSIC:
            self._toggle_music()
        elif action == Action.TOGGLE_SFX:
            self._toggle_sfx()
        elif action in (Action.BACK, Action.QUIT):
            self._return_to_title()

    def handle_action(self, action: Action) -> None:
        # When Hard Drop is disabled, Space acts identically to Enter (CONFIRM).
        if not self.state.hard_drop_enabled and action == Action.HARD_DROP:
            action = Action.CONFIRM

        if self.state.screen == GameScreen.TITLE:
            self._handle_title_action(action)
        elif self.state.screen == GameScreen.PLAYING:
            self._handle_playing_action(action)
        elif self.state.screen == GameScreen.PAUSED:
            self._handle_paused_action(action)
        else:
            self._handle_end_action(action)

    def _check_run_finished(self) -> None:
        if self._recorded_run:
            return
        if self.state.screen in (GameScreen.GAME_OVER, GameScreen.VICTORY):
            self._recorded_run = True
            self.audio.set_bgm_active(False)
            completed = self.state.screen == GameScreen.VICTORY
            self.state.is_new_record = self.storage.record_result(
                mode=self.state.mode,
                score=self.state.score,
                lines=self.state.lines,
                level=self.state.level,
                elapsed=self.state.elapsed,
                completed=completed,
            )

    def _build_render_context(self) -> RenderContext:
        return RenderContext(
            theme=get_theme(self.theme_key),
            ascii_mode=self.ascii_mode,
            music_enabled=self.audio.music_enabled,
            sfx_enabled=self.audio.sfx_enabled,
            audio_available=self.audio.available,
            menu_step=self.menu_step,
            menu_row=self.menu_row,
            high_scores=self.storage.get_scores(self.state.mode),
            best_entry=self.storage.best_score(self.state.mode),
            anim_tick=self._anim_tick,
        )

    def run(self) -> int:
        prev_sigint = signal.getsignal(signal.SIGINT)
        prev_sigterm = signal.getsignal(signal.SIGTERM)
        prev_sigwinch = getattr(signal, "SIGWINCH", None)
        old_winch_handler = signal.getsignal(prev_sigwinch) if prev_sigwinch else None

        def _stop_signal(_signum, _frame) -> None:
            self._running = False

        def _resize_signal(_signum, _frame) -> None:
            self._resized = True

        signal.signal(signal.SIGINT, _stop_signal)
        signal.signal(signal.SIGTERM, _stop_signal)
        if prev_sigwinch is not None:
            signal.signal(prev_sigwinch, _resize_signal)

        frame_budget = 1.0 / self.TARGET_FPS
        last_time = time.monotonic()

        try:
            with RawInput() as raw_in, TerminalScreen() as screen:
                while self._running:
                    now = time.monotonic()
                    dt = min(0.1, max(0.0, now - last_time))
                    last_time = now
                    self._anim_tick += dt

                    for action in raw_in.poll_actions():
                        self.handle_action(action)
                        if not self._running:
                            break

                    if not self._running:
                        break

                    self.state.tick(dt)
                    self._check_run_finished()

                    for sfx in self.state.drain_sounds():
                        self.audio.play_sfx(sfx)

                    ctx = self._build_render_context()
                    frame = self.renderer.render(self.state, ctx)
                    screen.present(frame)
                    self._resized = False

                    elapsed_frame = time.monotonic() - now
                    sleep_for = frame_budget - elapsed_frame
                    if sleep_for > 0:
                        time.sleep(sleep_for)
        finally:
            self.audio.close()
            signal.signal(signal.SIGINT, prev_sigint)
            signal.signal(signal.SIGTERM, prev_sigterm)
            if prev_sigwinch is not None and old_winch_handler is not None:
                signal.signal(prev_sigwinch, old_winch_handler)

        return 0
