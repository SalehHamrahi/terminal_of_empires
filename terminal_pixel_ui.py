"""Pixel-only terminal renderer for Terminal of Empires.

Version: 1.1 — solid territory fills, no halo/outline rendering. 

The battlefield contains no letters, numbers, or structure glyphs. Each game
cell is rasterized to a tiny RGB sprite and drawn using ANSI true-colour plus
Unicode upper-half blocks. One terminal cell carries two vertically stacked
pixels (foreground and background). The rest of the HUD remains readable text.

Linux/POSIX interactive terminal required; no Pygame or other dependency.
"""
from __future__ import annotations

from collections import deque
from contextlib import contextmanager
import os
import select
import shutil
import sys
import termios
import time
import tty
import unicodedata

from game import FARM, FORT, CASTLE, LAND, Position

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except ImportError:
    arabic_reshaper = None
    get_display = None

# UI palette
BG = (13, 18, 25)
PANEL = (21, 29, 39)
PANEL_2 = (27, 38, 49)
BORDER = (57, 72, 86)
TEXT_COLOR = (218, 226, 232)
MUTED = (132, 148, 160)
GOLD = (231, 183, 82)
GOOD = (83, 190, 128)
BAD = (224, 88, 79)

PLAYER_COLORS = [
    (67, 157, 238),   # blue
    (225, 82, 76),    # red
    (73, 184, 126),   # green
    (225, 174, 67),   # amber
    (166, 125, 224),  # violet
    (52, 184, 190),   # cyan
    (224, 129, 73),   # orange
    (207, 105, 164),  # pink
]

# Crisp 5x5 pixel-art sprites. At fit zoom the sprites are sampled down to
# three pixels per tile; zooming in reveals the complete five-pixel artwork.
# No tile outlines, territory glow, bloom, or alphabetic map glyphs are used.
MATERIALS = {
    "grass": (66, 111, 61),
    "soil": (128, 82, 43),
    "soil_dark": (78, 49, 31),
    "crop": (222, 187, 79),
    "leaf": (65, 133, 58),
    "leaf_light": (133, 184, 76),
    "stone": (133, 145, 151),
    "stone_light": (199, 207, 207),
    "stone_dark": (65, 75, 82),
    "roof": (151, 55, 48),
    "roof_light": (225, 104, 76),
    "window": (246, 205, 105),
    "gate": (52, 39, 31),
}

SPRITES = {
    LAND: (
        ("grass", "grass", "grass", "grass", "grass"),
        ("grass", "grass", "grass", "grass", "grass"),
        ("grass", "grass", "grass", "grass", "grass"),
        ("grass", "grass", "grass", "grass", "grass"),
        ("grass", "grass", "grass", "grass", "grass"),
    ),
    FARM: (
        ("soil_dark", "leaf", "leaf_light", "leaf", "soil_dark"),
        ("soil", "leaf_light", "leaf", "leaf_light", "soil"),
        ("soil", "crop", "soil", "crop", "soil"),
        ("soil_dark", "crop", "leaf", "crop", "soil_dark"),
        ("soil_dark", "soil", "soil_dark", "soil", "soil_dark"),
    ),
    FORT: (
        ("stone_dark", "stone_light", "stone_dark", "stone_light", "stone_dark"),
        ("stone_light", "stone", "stone", "stone", "stone_light"),
        ("stone", "stone_dark", "stone_light", "stone_dark", "stone"),
        ("stone", "stone", "stone", "stone", "stone"),
        ("stone_dark", "stone", "stone_dark", "stone", "stone_dark"),
    ),
    CASTLE: (
        ("stone_dark", "roof", "roof_light", "roof", "stone_dark"),
        ("roof", "roof_light", "roof", "roof_light", "roof"),
        ("stone_light", "stone", "window", "stone", "stone_light"),
        ("stone", "stone_light", "gate", "stone_light", "stone"),
        ("stone_dark", "stone", "stone_dark", "stone", "stone_dark"),
    ),
}

LABELS = {
    "en": {
        "title": "TERMINAL OF EMPIRES", "turn": "TURN", "map": "WORLD",
        "players": "PLAYERS", "resources": "RESOURCES", "territory": "TERRITORY",
        "buildings": "BUILDINGS", "selected": "SELECTED TILE", "neutral": "Neutral",
        "owner": "Owner", "type": "Terrain", "events": "RECENT ACTIONS",
        "active": "ACTIVE", "dead": "ELIMINATED", "land": "Open land",
        "farm": "Farm", "fort": "Fort", "castle": "Castle",
        "none": "Use arrow keys to inspect a tile",
        "controls": "WASD: pan  Arrows: inspect  +/-: pixel zoom  F: fit  Q/Esc: quit",
        "victory": "VICTORY", "no_events": "Waiting for actions...", "map_size": "MAP",
        "legend": "TERRAIN",
    },
    "fa": {
        "title": "امپراتوری‌ها", "turn": "نوبت", "map": "نقشه جهان",
        "players": "بازیکنان", "resources": "منابع", "territory": "قلمرو",
        "buildings": "ساختمان‌ها", "selected": "خانه انتخاب‌شده", "neutral": "بی‌طرف",
        "owner": "مالک", "type": "زمین", "events": "گزارش عملیات",
        "active": "در بازی", "dead": "حذف‌شده", "land": "زمین خالی",
        "farm": "مزرعه", "fort": "دژ", "castle": "قلعه",
        "none": "با کلیدهای جهت‌نما خانه‌ای را بررسی کن",
        "controls": "WASD: حرکت نقشه  جهت‌ها: بررسی  +/-: اندازه پیکسل  F: جا دادن  Q/Esc: خروج",
        "victory": "پیروزی", "no_events": "در انتظار عملیات...", "map_size": "نقشه",
        "legend": "انواع زمین",
    },
}


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(round(a[i] * (1.0 - amount) + b[i] * amount) for i in range(3))


class TerminalPixelUI:
    """Drop-in ToE UI whose battlefield is rendered only as coloured pixels."""

    def __init__(self, turn_delay: float = 0.15, language: str = "en"):
        self.turn_delay = max(0.0, float(turn_delay))
        self.language = language if language in LABELS else "en"
        self.text = LABELS[self.language]
        self.players: dict[str, object] = {}
        self.player_colors: dict[str, tuple[int, int, int]] = {}
        self.events = deque(maxlen=100)
        self.running = True
        self.initialized = False
        self._fd = None
        self._old_termios = None
        self.selected: Position | None = None
        self.camera_x = 0
        self.camera_y = 0
        self._camera_initialized = False
        self.pixel_size = 3
        self._last_toe = None
        self._last_turn = 0
        self._winner_names: set[str] = set()

    def add_player(self, player):
        self.players[player.name] = player
        if player.name not in self.player_colors:
            idx = len(self.player_colors) % len(PLAYER_COLORS)
            self.player_colors[player.name] = PLAYER_COLORS[idx]

    def add_event(self, player_name: str, success: bool, reason: str):
        self.events.append((str(player_name), bool(success), str(reason)))

    @contextmanager
    def show(self):
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise RuntimeError("Pixel terminal UI needs an interactive TTY.")
        self._fd = sys.stdin.fileno()
        self._old_termios = termios.tcgetattr(self._fd)
        try:
            tty.setcbreak(self._fd)
            # Alternate screen, hide cursor, disable autowrap.
            sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[2J\x1b[H\x1b[0m")
            sys.stdout.flush()
            self.initialized = True
            self.running = True
            yield self
        finally:
            self.initialized = False
            try:
                if self._old_termios is not None:
                    termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old_termios)
            finally:
                sys.stdout.write("\x1b[0m\x1b[?25h\x1b[?7h\x1b[?1049l")
                sys.stdout.flush()
                self._old_termios = None
                self._fd = None

    # ---------- terminal and text helpers ----------
    def _terminal_size(self):
        size = shutil.get_terminal_size(fallback=(160, 50))
        return max(72, size.columns), max(24, size.lines)

    def _shape(self, value):
        value = str(value)
        if self.language == "fa" and arabic_reshaper and get_display:
            try:
                return get_display(arabic_reshaper.reshape(value))
            except Exception:
                return value
        return value

    @staticmethod
    def _cell_width(text):
        width = 0
        for char in str(text):
            if unicodedata.combining(char):
                continue
            width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        return width

    def _fit(self, value, width, align="left"):
        width = max(0, int(width))
        text = self._shape(value)
        if self._cell_width(text) > width:
            out, used = [], 0
            for char in text:
                cw = 0 if unicodedata.combining(char) else (2 if unicodedata.east_asian_width(char) in ("W", "F") else 1)
                if used + cw > max(0, width - 1):
                    break
                out.append(char)
                used += cw
            text = "".join(out) + ("…" if width else "")
        pad = max(0, width - self._cell_width(text))
        if align == "right":
            return " " * pad + text
        if align == "center":
            left = pad // 2
            return " " * left + text + " " * (pad - left)
        return text + " " * pad

    @staticmethod
    def _ansi_rgb(rgb, foreground=False):
        mode = 38 if foreground else 48
        return f"\x1b[{mode};2;{rgb[0]};{rgb[1]};{rgb[2]}m"

    @staticmethod
    def _paint(text, fg=None, bg=None, bold=False, dim=False):
        codes = []
        if bold:
            codes.append("1")
        if dim:
            codes.append("2")
        if fg:
            codes.extend(("38", "2", str(fg[0]), str(fg[1]), str(fg[2])))
        if bg:
            codes.extend(("48", "2", str(bg[0]), str(bg[1]), str(bg[2])))
        return f"\x1b[{';'.join(codes)}m{text}\x1b[0m" if codes else str(text)

    def _terminal_rgb_supported(self):
        colorterm = os.environ.get("COLORTERM", "").lower()
        term = os.environ.get("TERM", "").lower()
        return colorterm in {"truecolor", "24bit"} or any(
            key in term for key in ("kitty", "foot", "wezterm", "direct", "truecolor", "alacritty")
        )

    @staticmethod
    def _to_256(rgb):
        r, g, b = (max(0, min(255, int(v))) for v in rgb)
        return 16 + 36 * round(r / 255 * 5) + 6 * round(g / 255 * 5) + round(b / 255 * 5)

    def _pixel_cell(self, top, bottom):
        """Encode two vertically adjacent RGB pixels in one terminal cell."""
        if self._terminal_rgb_supported():
            if top == bottom:
                return self._ansi_rgb(bottom) + " "
            return self._ansi_rgb(top, True) + self._ansi_rgb(bottom) + "▀"
        if top == bottom:
            return f"\x1b[48;5;{self._to_256(bottom)}m "
        return f"\x1b[38;5;{self._to_256(top)};48;5;{self._to_256(bottom)}m▀"

    # ---------- pixel map ----------
    def _stats(self, toe):
        stats = {p.name: {FARM: 0, FORT: 0, CASTLE: 0, "tiles": 0} for p in toe.players.values()}
        total = max(1, toe.map_size.x * toe.map_size.y)
        for terrain in toe.world.values():
            if terrain.owner in stats:
                stats[terrain.owner]["tiles"] += 1
                if terrain.structure in (FARM, FORT, CASTLE):
                    stats[terrain.owner][terrain.structure] += 1
        for player in toe.players.values():
            stats[player.name]["percent"] = int(stats[player.name]["tiles"] * 100 / total)
        return stats

    def _layout(self, toe):
        cols, rows = self._terminal_size()
        usable_cols = cols - 1  # avoid terminal autowrap at the final column
        outer = max(0, (usable_cols - 1))
        sidebar_w = min(34, max(25, usable_cols // 5))
        gap = 2
        map_panel_w = max(28, outer - sidebar_w - gap)
        map_inner_w = map_panel_w - 2
        header_rows = 3
        footer_rows = 6
        body_h = max(6, rows - header_rows - footer_rows)
        map_inner_lines = max(2, body_h - 2)
        max_pixel_h = map_inner_lines * 2
        fit_w = max(1, map_inner_w // max(1, toe.map_size.x))
        fit_h = max(1, max_pixel_h // max(1, toe.map_size.y))
        fit_size = max(1, min(6, fit_w, fit_h))
        if not self._camera_initialized:
            self.pixel_size = min(3, fit_size)
            self._camera_initialized = True
        self.pixel_size = max(1, min(6, self.pixel_size))
        visible_x = max(1, min(toe.map_size.x, map_inner_w // self.pixel_size))
        visible_y = max(1, min(toe.map_size.y, max_pixel_h // self.pixel_size))
        self.camera_x = max(0, min(self.camera_x, max(0, toe.map_size.x - visible_x)))
        self.camera_y = max(0, min(self.camera_y, max(0, toe.map_size.y - visible_y)))
        return {
            "cols": usable_cols, "rows": rows, "sidebar_w": sidebar_w,
            "gap": gap, "map_w": map_panel_w, "map_inner_w": map_inner_w,
            "body_h": body_h, "map_inner_lines": map_inner_lines,
            "visible_x": visible_x, "visible_y": visible_y,
            "pixel_size": self.pixel_size,
        }

    def _owner_ground(self, owner):
        """Return a solid territory fill; ownership is never a bright outline."""
        grass = MATERIALS["grass"]
        if owner is None:
            return grass
        accent = self.player_colors.get(owner, (190, 190, 190))
        # Strong, even tint on every pixel in owned open land. This makes the
        # territory read as a filled region instead of a hollow neon contour.
        return _mix(grass, accent, 0.66)

    def _sprite_pixels(self, structure, owner, x, y, size):
        """Scale the hand-authored 3x3 sprite using nearest-neighbour sampling."""
        source = SPRITES.get(structure, SPRITES[LAND])
        source_size = len(source)
        accent = self.player_colors.get(owner)
        rows = []
        for py in range(size):
            sy = source_size // 2 if size <= 1 else round(py * (source_size - 1) / (size - 1))
            row = []
            for px in range(size):
                sx = source_size // 2 if size <= 1 else round(px * (source_size - 1) / (size - 1))
                key = source[sy][sx]
                if structure == LAND:
                    color = self._owner_ground(owner)
                else:
                    color = MATERIALS[key]
                    # A single team-coloured banner pixel identifies the owner
                    # of a structure. It is part of the sprite, never an outline.
                    if accent is not None and sy == 0 and sx == source_size // 2:
                        color = accent
                row.append(color)
            rows.append(row)
        return rows

    def _draw_pixel_tile(self, canvas, toe, x, y, size):
        """Paste one sprite into the pixel canvas without tile/territory borders."""
        terrain = toe.world[Position(x, y)]
        pixels = self._sprite_pixels(terrain.structure, terrain.owner, x, y, size)

        # Selection is indicated by one gold pixel only. No rectangular frame,
        # glow, bloom, or bright perimeter is drawn around selected/owned tiles.
        if self.selected == Position(x, y):
            pixels[0][0] = GOLD

        for py in range(size):
            for px in range(size):
                canvas[y * size + py][x * size + px] = pixels[py][px]

    def _render_pixel_canvas(self, canvas, width, height):
        lines = []
        for py in range(0, height, 2):
            parts = []
            for px in range(width):
                top = canvas[py][px]
                bottom = canvas[py + 1][px] if py + 1 < height else top
                parts.append(self._pixel_cell(top, bottom))
            parts.append("\x1b[0m")
            lines.append("".join(parts))
        return lines

    # ---------- panels ----------
    def _map_panel(self, toe, layout):
        inner = layout["map_inner_w"]
        size = layout["pixel_size"]
        vx, vy = layout["visible_x"], layout["visible_y"]
        px_w, px_h = vx * size, vy * size
        canvas = [[BG for _ in range(px_w)] for _ in range(px_h)]
        for sy in range(vy):
            y = self.camera_y + sy
            for sx in range(vx):
                x = self.camera_x + sx
                self._draw_pixel_tile(canvas, toe, x, y, size)
        pixel_lines = self._render_pixel_canvas(canvas, px_w, px_h)

        title = f" {self.text['map']}  {toe.map_size.x}×{toe.map_size.y}  ·  {size}px "
        top = "╭" + self._paint(self._fit(title, inner, "left"), GOLD, PANEL, True) + "╮"
        blank = "│" + " " * inner + "│"
        map_rows = len(pixel_lines)
        vertical_pad = max(0, (layout["map_inner_lines"] - map_rows) // 2)
        lines = [top] + [blank] * vertical_pad
        pixel_width = px_w
        left_pad = max(0, (inner - pixel_width) // 2)
        for row in pixel_lines:
            content = " " * left_pad + row + " " * max(0, inner - left_pad - pixel_width)
            lines.append("│" + content + "│")
        while len(lines) < layout["body_h"] - 1:
            lines.append(blank)
        lines.append("╰" + "─" * inner + "╯")
        return lines[:layout["body_h"]]

    def _sidebar(self, toe, layout, stats):
        inner = layout["sidebar_w"] - 2
        lines = ["╭" + self._paint(self._fit(f" {self.text['players']} ", inner), GOLD, PANEL, True) + "╮"]
        lines.append("│" + self._fit(str(len(toe.players)), inner, "right") + "│")
        lines.append("├" + "─" * inner + "┤")
        for player in toe.players.values():
            if len(lines) > layout["body_h"] - 12:
                break
            accent = self.player_colors.get(player.name, TEXT_COLOR)
            state_key = "active" if player.alive else "dead"
            state_color = GOOD if player.alive else BAD
            name_width = max(1, inner - 2)
            name_fit = self._fit(player.name, name_width)
            lines.append("│" + self._paint("●", accent, bold=True) + " " + self._paint(name_fit, TEXT_COLOR, bold=True) + "│")
            lines.append("│" + self._fit(f"{self.text['resources']}: {player.resources}", inner) + "│")
            st = stats[player.name]
            lines.append("│" + self._fit(f"{self.text['territory']}: {st['percent']}% ({st['tiles']})", inner) + "│")
            lines.append("│" + self._fit(f"F:{st[FARM]}  S:{st[FORT]}  C:{st[CASTLE]}", inner) + "│")
            lines.append("│" + self._paint(self._fit(self.text[state_key], inner), state_color) + "│")
            bar_w = max(1, inner - 2)
            filled = min(bar_w, round(bar_w * st["percent"] / 100))
            bar = self._paint(" " * filled, bg=accent) + self._paint(" " * (bar_w - filled), bg=BORDER)
            lines.append("│ " + bar + " │")
            lines.append("├" + "─" * inner + "┤")
        lines.append("│" + self._paint(self._fit(self.text["selected"], inner), GOLD, bold=True) + "│")
        if self.selected is not None and self.selected in toe.world:
            pos = self.selected
            terrain = toe.world[pos]
            structure_key = {LAND: "land", FARM: "farm", FORT: "fort", CASTLE: "castle"}.get(terrain.structure, "land")
            lines.append("│" + self._fit(f"x={pos.x}  y={pos.y}", inner) + "│")
            lines.append("│" + self._fit(f"{self.text['type']}: {self.text[structure_key]}", inner) + "│")
            owner_name = terrain.owner if terrain.owner is not None else self.text["neutral"]
            lines.append("│" + self._fit(f"{self.text['owner']}: {owner_name}", inner) + "│")
        else:
            lines.append("│" + self._fit(self.text["none"], inner) + "│")
        while len(lines) < layout["body_h"] - 1:
            lines.append("│" + " " * inner + "│")
        lines.append("╰" + "─" * inner + "╯")
        return lines[:layout["body_h"]]

    def _events_panel(self, layout):
        width = layout["cols"]
        max_events = 3 if layout["rows"] >= 30 else 1
        lines = [self._paint(self.text["events"], GOLD, bold=True)]
        if not self.events:
            lines.append(self._paint(self.text["no_events"], MUTED))
        else:
            for player, success, reason in list(self.events)[-max_events:]:
                mark = "✓" if success else "×"
                color = GOOD if success else BAD
                name_color = self.player_colors.get(player, TEXT_COLOR)
                prefix = f"{mark} {player}: "
                max_reason = max(0, width - self._cell_width(prefix) - 2)
                reason = self._fit(reason, max_reason)
                lines.append(
                    self._paint(mark, color, bold=True) + " " +
                    self._paint(player, name_color, bold=True) + ": " + reason
                )
        return lines

    # ---------- full frame and input ----------
    def compose_frame(self, toe, turn_number, winner_names=None):
        winner_names = winner_names or set()
        layout = self._layout(toe)
        stats = self._stats(toe)
        cols, rows = layout["cols"], layout["rows"]
        title = self._paint(self._shape(self.text["title"]), TEXT_COLOR, bold=True)
        meta_text = f"{self.text['turn']} {turn_number:03d}  |  {self.text['map_size']} {toe.map_size.x}×{toe.map_size.y}"
        if winner_names:
            meta_text += f"  |  {self.text['victory']}: {', '.join(sorted(winner_names))}"
        meta = self._paint(self._shape(meta_text), GOLD, bold=True)
        title_width = self._cell_width(self._shape(self.text["title"]))
        meta_width = self._cell_width(self._shape(meta_text))
        lines = [title + " " * max(1, cols - title_width - meta_width - 2) + meta]

        summary_parts = []
        for player in toe.players.values():
            accent = self.player_colors.get(player.name, TEXT_COLOR)
            st = stats[player.name]
            summary_parts.append(
                self._paint("●", accent, bold=True) + " " +
                self._paint(self._shape(player.name), accent, bold=True) +
                self._paint(self._shape(f"  {player.resources}$  {self.text['territory']}:{st['percent']}%  F:{st[FARM]} S:{st[FORT]} C:{st[CASTLE]}"), TEXT_COLOR)
            )
        summary = "   │   ".join(summary_parts)
        lines.append(summary[:cols * 5])
        lines.append(self._paint("─" * cols, BORDER))

        map_lines = self._map_panel(toe, layout)
        side_lines = self._sidebar(toe, layout, stats)
        for idx in range(layout["body_h"]):
            left = map_lines[idx] if idx < len(map_lines) else ""
            right = side_lines[idx] if idx < len(side_lines) else ""
            lines.append(" " + left + " " * layout["gap"] + right)

        lines.append(self._paint("─" * cols, BORDER))
        for event_line in self._events_panel(layout):
            lines.append(event_line)
        lines.append(self._paint(self._shape(self.text["controls"]), MUTED))

        lines = lines[:rows]
        while len(lines) < rows:
            lines.append("")
        # Home + erase-to-EOL; no full-screen clear per frame, reducing flicker.
        return "\x1b[0m\x1b[H" + "\n".join(line + "\x1b[K" for line in lines) + "\x1b[0m"

    def _ensure_selection_visible(self, toe, layout):
        if self.selected is None:
            return
        if self.selected.x < self.camera_x:
            self.camera_x = self.selected.x
        elif self.selected.x >= self.camera_x + layout["visible_x"]:
            self.camera_x = self.selected.x - layout["visible_x"] + 1
        if self.selected.y < self.camera_y:
            self.camera_y = self.selected.y
        elif self.selected.y >= self.camera_y + layout["visible_y"]:
            self.camera_y = self.selected.y - layout["visible_y"] + 1

    def _handle_keys(self, toe, data):
        keys = []
        idx = 0
        while idx < len(data):
            if data[idx:idx + 3] in (b"\x1b[A", b"\x1b[B", b"\x1b[C", b"\x1b[D"):
                keys.append({b"\x1b[A": "UP", b"\x1b[B": "DOWN", b"\x1b[C": "RIGHT", b"\x1b[D": "LEFT"}[data[idx:idx + 3]])
                idx += 3
            else:
                try:
                    keys.append(data[idx:idx + 1].decode("ascii"))
                except UnicodeDecodeError:
                    pass
                idx += 1
        layout = self._layout(toe)
        for key in keys:
            lower = key.lower() if len(key) == 1 else key
            if lower in ("q", "Q", "\x1b"):
                self.running = False
            elif lower == "w":
                self.camera_y = max(0, self.camera_y - 1)
            elif lower == "s":
                self.camera_y = min(max(0, toe.map_size.y - layout["visible_y"]), self.camera_y + 1)
            elif lower == "a":
                self.camera_x = max(0, self.camera_x - 1)
            elif lower == "d":
                self.camera_x = min(max(0, toe.map_size.x - layout["visible_x"]), self.camera_x + 1)
            elif lower in ("+", "="):
                self.pixel_size = min(6, self.pixel_size + 1)
            elif lower == "-":
                self.pixel_size = max(1, self.pixel_size - 1)
            elif lower in ("f", "F", "0"):
                self.pixel_size = self._fit_pixel_size(toe)
                self.camera_x = self.camera_y = 0
            elif key in ("UP", "DOWN", "LEFT", "RIGHT"):
                if self.selected is None:
                    self.selected = Position(toe.map_size.x // 2, toe.map_size.y // 2)
                dx, dy = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}[key]
                self.selected = Position(
                    max(0, min(toe.map_size.x - 1, self.selected.x + dx)),
                    max(0, min(toe.map_size.y - 1, self.selected.y + dy)),
                )
        self._ensure_selection_visible(toe, self._layout(toe))

    def _fit_pixel_size(self, toe):
        cols, rows = self._terminal_size()
        usable = cols - 1
        sidebar = min(34, max(25, usable // 5))
        map_inner = max(1, usable - sidebar - 2 - 4)
        map_lines = max(2, rows - 3 - 6 - 2)
        return max(1, min(6, map_inner // max(1, toe.map_size.x), (map_lines * 2) // max(1, toe.map_size.y)))

    def _poll_input(self, toe, timeout):
        if self._fd is None:
            time.sleep(timeout)
            return
        ready, _, _ = select.select([self._fd], [], [], max(0.0, timeout))
        if ready:
            data = os.read(self._fd, 128)
            if data:
                self._handle_keys(toe, data)

    def render(self, toe, turn_number, winners=None, running_in_fullscreen=True):
        if not self.initialized or not self.running:
            return
        self._last_toe = toe
        self._last_turn = turn_number
        self._winner_names = {p.name for p in winners} if winners else set()
        layout = self._layout(toe)
        self._ensure_selection_visible(toe, layout)
        frame = self.compose_frame(toe, turn_number, self._winner_names)
        sys.stdout.write(frame)
        sys.stdout.flush()
        if self._winner_names:
            self._wait_for_close(toe)
        else:
            end = time.monotonic() + self.turn_delay
            while self.running and time.monotonic() < end:
                self._poll_input(toe, min(0.04, end - time.monotonic()))
            if not self.running:
                raise KeyboardInterrupt

    def _wait_for_close(self, toe):
        while self.running:
            self._poll_input(toe, 0.1)
        raise KeyboardInterrupt
