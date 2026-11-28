"""TrueColor (24-bit ANSI) visual themes and block styling."""

from __future__ import annotations

from dataclasses import dataclass

RGB = tuple[int, int, int]

RESET = "\x1b[0m"
BOLD = "\x1b[1m"
DIM = "\x1b[2m"


def fg(rgb: RGB) -> str:
    return f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def bg(rgb: RGB) -> str:
    return f"\x1b[48;2;{rgb[0]};{rgb[1]};{rgb[2]}m"


def clamp_rgb(r: int, g: int, b: int) -> RGB:
    return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))


def brighten(rgb: RGB, amount: int = 55) -> RGB:
    return clamp_rgb(rgb[0] + amount, rgb[1] + amount, rgb[2] + amount)


def darken(rgb: RGB, factor: float = 0.45) -> RGB:
    return clamp_rgb(int(rgb[0] * factor), int(rgb[1] * factor), int(rgb[2] * factor))


@dataclass(frozen=True)
class Theme:
    key: str
    name: str
    bg_main: RGB
    bg_board: RGB
    bg_panel: RGB
    border: RGB
    border_accent: RGB
    text: RGB
    text_dim: RGB
    accent: RGB
    warning: RGB
    grid_dot: RGB
    flash_bg: RGB
    flash_fg: RGB
    pieces: dict[str, RGB]

    def block_str(self, kind: str, ascii_mode: bool = False) -> str:
        """Render a single 2-column square mino with subtle bevel shading."""
        base = self.pieces[kind]
        if ascii_mode:
            return f"{bg(base)}{fg(darken(base, 0.25))}[]{RESET}"
        hi = brighten(base, 65)
        return f"{bg(base)}{fg(hi)}▀█{RESET}"

    def ghost_str(self, kind: str, ascii_mode: bool = False) -> str:
        """Render a ghost-piece preview cell."""
        base = self.pieces[kind]
        glyph = "[]" if ascii_mode else "░░"
        return f"{bg(self.bg_board)}{fg(darken(base, 0.72))}{glyph}{RESET}"

    def empty_cell_str(self, ascii_mode: bool = False) -> str:
        dot = ". " if ascii_mode else "· "
        return f"{bg(self.bg_board)}{fg(self.grid_dot)}{dot}{RESET}"

    def flash_cell_str(self, phase: bool, ascii_mode: bool = False) -> str:
        if phase:
            glyph = "##" if ascii_mode else "██"
            return f"{bg(self.flash_bg)}{fg(self.flash_fg)}{glyph}{RESET}"
        glyph = "==" if ascii_mode else "▓▓"
        return f"{bg(self.accent)}{fg(self.flash_bg)}{glyph}{RESET}"


THEMES: dict[str, Theme] = {
    "classic": Theme(
        key="classic",
        name="Classic Arcade",
        bg_main=(14, 16, 26),
        bg_board=(10, 12, 20),
        bg_panel=(20, 24, 38),
        border=(105, 125, 165),
        border_accent=(245, 205, 65),
        text=(240, 244, 255),
        text_dim=(135, 148, 175),
        accent=(255, 210, 60),
        warning=(255, 95, 95),
        grid_dot=(36, 42, 62),
        flash_bg=(255, 255, 255),
        flash_fg=(255, 235, 140),
        pieces={
            "I": (0, 220, 240),
            "O": (245, 215, 20),
            "T": (175, 65, 235),
            "S": (55, 215, 75),
            "Z": (235, 55, 65),
            "J": (55, 105, 245),
            "L": (245, 145, 25),
        },
    ),
    "gameboy": Theme(
        key="gameboy",
        name="Game Boy DMG",
        bg_main=(15, 56, 15),
        bg_board=(155, 188, 15),
        bg_panel=(139, 172, 15),
        border=(15, 56, 15),
        border_accent=(48, 98, 48),
        text=(15, 56, 15),
        text_dim=(48, 98, 48),
        accent=(15, 56, 15),
        warning=(15, 56, 15),
        grid_dot=(132, 166, 15),
        flash_bg=(220, 242, 120),
        flash_fg=(15, 56, 15),
        pieces={
            "I": (15, 56, 15),
            "O": (48, 98, 48),
            "T": (30, 78, 30),
            "S": (64, 114, 42),
            "Z": (22, 66, 22),
            "J": (38, 86, 38),
            "L": (54, 104, 48),
        },
    ),
    "neon": Theme(
        key="neon",
        name="Neon Cyber",
        bg_main=(8, 8, 18),
        bg_board=(6, 6, 14),
        bg_panel=(16, 14, 34),
        border=(80, 60, 170),
        border_accent=(0, 245, 255),
        text=(235, 245, 255),
        text_dim=(125, 120, 175),
        accent=(0, 245, 255),
        warning=(255, 55, 145),
        grid_dot=(30, 26, 58),
        flash_bg=(255, 255, 255),
        flash_fg=(0, 245, 255),
        pieces={
            "I": (0, 255, 255),
            "O": (255, 240, 30),
            "T": (230, 45, 255),
            "S": (50, 255, 130),
            "Z": (255, 40, 105),
            "J": (60, 130, 255),
            "L": (255, 135, 20),
        },
    ),
    "synthwave": Theme(
        key="synthwave",
        name="Synthwave Sunset",
        bg_main=(24, 10, 38),
        bg_board=(18, 8, 30),
        bg_panel=(38, 16, 58),
        border=(195, 70, 165),
        border_accent=(255, 185, 65),
        text=(255, 238, 245),
        text_dim=(185, 125, 175),
        accent=(255, 185, 65),
        warning=(255, 75, 115),
        grid_dot=(58, 28, 82),
        flash_bg=(255, 245, 210),
        flash_fg=(255, 95, 175),
        pieces={
            "I": (70, 240, 255),
            "O": (255, 215, 75),
            "T": (245, 85, 215),
            "S": (95, 235, 185),
            "Z": (255, 75, 120),
            "J": (125, 115, 255),
            "L": (255, 135, 65),
        },
    ),
}

THEME_ORDER: tuple[str, ...] = ("classic", "gameboy", "neon", "synthwave")


def get_theme(key: str) -> Theme:
    return THEMES.get(key, THEMES["classic"])


def next_theme_key(current_key: str) -> str:
    try:
        idx = THEME_ORDER.index(current_key)
    except ValueError:
        return THEME_ORDER[0]
    return THEME_ORDER[(idx + 1) % len(THEME_ORDER)]
