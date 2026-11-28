# Terminal Tetris

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen.svg)](#)
[![Platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey.svg)](#audio--platform-support)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)

A crisp, zero-dependency **Terminal Tetris** written in pure Python 3 — featuring **24-bit TrueColor** visuals, a synthesized **4-channel 8-bit chiptune soundtrack (*Korobeiniki*)** with 16 retro SFX, **Classic (Old Rules)** mode by default, and optional Modern Guideline modes & switchable themes.

<table>
  <tr>
    <td align="center">
      <img src="screenshots/title-screen.png" alt="Title Screen — Two-Step Mode Setup and High Scores" width="420" /><br />
      <sub><b>Title Screen</b> — Mode Selector & High Scores (Synthwave Sunset)</sub>
    </td>
    <td align="center">
      <img src="screenshots/neon-cyber.png" alt="Neon Cyber Theme Gameplay" width="420" /><br />
      <sub><b>Gameplay</b> — Neon Cyber Theme</sub>
    </td>
  </tr>
</table>

<details>
<summary><b>More Screenshots (Themes & Game Over Overlay)</b></summary>
<br />
<table>
  <tr>
    <td align="center">
      <img src="screenshots/classic-arcade.png" alt="Classic Arcade Theme" width="280" /><br />
      <sub><b>Classic Arcade</b></sub>
    </td>
    <td align="center">
      <img src="screenshots/synthwave-sunset.png" alt="Synthwave Sunset Theme" width="280" /><br />
      <sub><b>Synthwave Sunset</b></sub>
    </td>
    <td align="center">
      <img src="screenshots/game-over.png" alt="Game Over Overlay & Hold Piece" width="280" /><br />
      <sub><b>Game Over Overlay & Hold</b></sub>
    </td>
  </tr>
</table>
</details>

---

## Highlights

- **Classic Mode First** — Authentic old-school rules out of the box (NES-style 1-reroll RNG, no wall kicks, 1 Next preview, no Hold, classic gravity lock, NES scoring) with optional **Modern Marathon**, **40-Line Sprint**, and **2-Minute Ultra** modes.
- **Built-in 8-Bit Chiptune Audio** — Pure-Python 44.1 kHz synthesizer generating a 4-channel *Korobeiniki* theme (pulse lead with vibrato, parallel-thirds harmony, punchy bass, subtle percussion) plus 16 retro SFX streamed through a low-latency mixer. Zero audio files or third-party packages required.
- **24-Bit TrueColor & 4 Themes** — Flicker-free synchronized terminal rendering (`DEC 2026`), beveled square blocks, line-clear flash animations, floating score callouts, and 4 live-switchable themes (*Classic Arcade*, *Game Boy DMG*, *Neon Cyber*, *Synthwave Sunset*) plus `--ascii` mode.
- **Two-Step Arcade Setup** — Pick your mode first, hit `Enter` to dial Start Level, Hard Drop (`ON` / `OFF`), and Theme, then press `Enter` again to jump right in.
- **Persistent Local High Scores** — Tracks your top 5 records per mode (highest score or fastest 40-Line Sprint time) along with your saved theme, audio, and Hard Drop preferences.
- **Zero External Dependencies** — Standard library Python 3.10+ only; fits comfortably in any terminal `68×24` or larger (including classic `80×24`).

---

## Quick Play & Install

### Play Instantly (No Clone Needed)
Using [`uv`](https://docs.astral.sh/uv/):
```bash
uvx --from git+https://github.com/Omaar26/terminal-tetris terminal-tetris
```

### Install Globally as `terminal-tetris`
Install once so you can launch `terminal-tetris` from anywhere:

```bash
# Using uv:
uv tool install git+https://github.com/Omaar26/terminal-tetris

# Or using pipx:
pipx install git+https://github.com/Omaar26/terminal-tetris
```

Then simply run:
```bash
terminal-tetris
```

### Run From a Local Clone
```bash
git clone https://github.com/Omaar26/terminal-tetris.git
cd terminal-tetris

# Run directly (no install required):
python3 play.py

# Or install locally in editable mode:
uv tool install -e .
# (or: pipx install -e .)
```

To uninstall later:
```bash
uv tool uninstall terminal-tetris   # or: pipx uninstall terminal-tetris
```

---

## Game Modes

| Mode | Randomizer & Rotation | Features & Scoring |
|---|---|---|
| **Classic (Old Rules)** *(Default)* | NES 1-reroll RNG · strict in-place rotation (no wall kicks) | 1 Next piece, no Hold, Ghost off by default (`G` to toggle), optional Hard Drop (`H`), classic gravity lock, NES scoring (`40 / 100 / 300 / 1200 × (level + 1)`). |
| **Modern Marathon** | 7-Bag · SRS rotation with wall kicks | 4-piece Next queue, Hold (`C`/`Tab`), Ghost piece, 500 ms lock delay with move resets, T-Spins, Back-to-Back, Combos, and Perfect Clears. |
| **40-Line Sprint** | Modern rules | Clear 40 lines in the fastest possible time. |
| **2-Minute Ultra** | Modern rules | Score as many points as possible before the 2:00 clock runs out. |

> **Contact Rotation Rule**: While a falling piece is orthogonally touching any locked piece on the board, rotation is locked until you move clear.

---

## Color Themes

Cycle themes live anytime with **`T`** or pass `--theme <name>`:

| Key | Theme | Palette |
|---|---|---|
| `classic` | **Classic Arcade** *(Default)* | Iconic saturated Tetris colors on dark navy |
| `gameboy` | **Game Boy DMG** | Authentic 4-shade olive-green LCD palette |
| `neon` | **Neon Cyber** | Electric cyan, magenta, lime, and amber on obsidian |
| `synthwave` | **Synthwave Sunset** | Retro-future magenta, violet, cyan, and gold |

Need a minimal terminal fallback? Pass `--ascii` for pure ASCII blocks and borders.

---

## Controls

### Title Menu (Two-Step Setup)
| Step | Keys | Action |
|---|---|---|
| **Step 1 · Mode** | `↑` / `↓` (or `←` / `→`) | Select game mode |
| | `Enter` (or `Space`) | Confirm mode and proceed to Settings |
| **Step 2 · Settings** | `↑` / `↓` | Move between **Start Level**, **Hard Drop**, and **Theme** |
| | `←` / `→` | Adjust the highlighted setting |
| | `Enter` (or `Space`) | Start the game |
| | `Esc` | Go back to Step 1 (Mode selection) |

### In-Game
| Key | Action |
|---|---|
| `←` / `→` or `A` / `D` | Move left / right |
| `↓` or `S` | Soft drop |
| `Space` | Hard drop *(or acts identically to `Enter` when Hard Drop is disabled)* |
| `↑`, `W`, or `X` | Rotate clockwise |
| `Z` | Rotate counter-clockwise |
| `E` | Rotate 180° *(Modern modes)* |
| `C` or `Tab` | Hold piece *(Modern modes)* |
| `H` | Toggle Hard Drop (`ON` / `OFF`) |
| `G` | Toggle Ghost piece guide |
| `T` | Cycle color theme |
| `M` / `N` | Toggle background music / sound effects |
| `P` | Pause / resume *(music resumes where you left off)* |
| `R` | Quick restart |
| `Esc` / `Q` | Return to Title menu / quit |

---

## CLI Options

```bash
terminal-tetris                                          # Open Title menu (Classic mode)
terminal-tetris --mode classic --theme gameboy --level 5 --play
terminal-tetris --mode marathon --theme neon
terminal-tetris --no-hard-drop                           # Disable Hard Drop (Space = Enter)
terminal-tetris --no-music                               # SFX only
terminal-tetris --no-sound                               # Silent mode
terminal-tetris --ascii                                  # Pure ASCII glyphs
terminal-tetris --help                                   # Show all CLI flags
```

---

## Audio & Platform Support

Requires **Python 3.10+** and an interactive terminal of at least **`68×24`** characters (24-bit TrueColor recommended, e.g. Ghostty, Kitty, Alacritty, WezTerm, iTerm2, GNOME Terminal, Konsole, or Windows Terminal).

| Platform | Audio Backend (Auto-Detected) | Save File Location |
|---|---|---|
| **Linux** | Real-time low-latency raw PCM mixer via PipeWire (`pw-play`), PulseAudio (`paplay`), ALSA (`aplay`), SoX (`play`), or `ffplay` | `~/.local/share/terminal-tetris/data.json` *(or `$XDG_DATA_HOME`)* |
| **macOS** | SoX (`play`) raw PCM mixer if installed, or built-in `afplay` out of the box | `~/Library/Application Support/terminal-tetris/data.json` |
| **Windows** | Built-in `winsound` (SFX) + `winmm` MCI (looping BGM) | `%APPDATA%\terminal-tetris\data.json` |

If no audio player is available, the game falls back cleanly to silent mode.

---

## Development & Tests

Run the full unit test suite (standard library `unittest`, zero dev dependencies):

```bash
python3 -m unittest discover -s tests -v
```

### Project Layout
```text
terminal-tetris/
├── pyproject.toml       # Package metadata & `terminal-tetris` entry point
├── play.py              # Standalone quick launcher
├── screenshots/         # Real terminal screenshots for README
├── tetris/
│   ├── __main__.py      # CLI argument parser & entry point
│   ├── app.py           # 60 FPS loop, two-step menu, signal handling
│   ├── audio.py         # 44.1 kHz chiptune synth & cross-platform audio engine
│   ├── board.py         # 10×24 grid, collision, contact check, line clearing
│   ├── constants.py     # Geometry, SRS kicks, gravity & scoring curves
│   ├── game.py          # Core state machine (Classic & Modern rules)
│   ├── input.py         # Non-blocking raw input (POSIX termios + Windows msvcrt)
│   ├── pieces.py        # Classic & 7-Bag randomizers, rotation, T-Spin detection
│   ├── renderer.py      # Synchronized 24-bit TrueColor ANSI frame renderer
│   ├── storage.py       # Local JSON high scores & preferences
│   └── themes.py        # 4 TrueColor palettes & block styling
└── tests/               # Unit tests covering all modules
```

## License

Released under the [MIT License](LICENSE).
