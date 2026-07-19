"""Small Pygame drawing helpers used by the main game screen.

The module does not import Pygame at import time.  As a result, command-line
validation and non-UI tests still work on machines where the optional display
dependency has not yet been installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Sequence


Color = tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    background: Color = (12, 17, 28)
    panel: Color = (24, 32, 48)
    panel_alt: Color = (31, 42, 61)
    border: Color = (66, 81, 105)
    text: Color = (238, 242, 250)
    muted: Color = (151, 164, 188)
    cyan: Color = (52, 211, 255)
    green: Color = (60, 220, 125)
    yellow: Color = (250, 204, 70)
    red: Color = (247, 79, 88)
    purple: Color = (184, 104, 255)
    blue: Color = (76, 151, 255)
    orange: Color = (255, 145, 55)


THEME = Theme()

NAMED_COLORS: dict[str, Color] = {
    "green": THEME.green,
    "yellow": THEME.yellow,
    "red": THEME.red,
    "purple": THEME.purple,
    "blue": THEME.blue,
    "orange": THEME.orange,
    "cyan": THEME.cyan,
    "white": THEME.text,
    "gray": THEME.muted,
    "grey": THEME.muted,
    "rainbow": THEME.cyan,
}


def result_color(name: Any, default: Color | None = None) -> Color:
    """Return the display color for a result/color name."""

    if name is None:
        return default or THEME.muted
    key = str(getattr(name, "value", name)).strip().lower()
    grade_aliases = {
        "perfect": "green",
        "good": "green",
        "ok": "yellow",
        "miss": "red",
        "extra": "red",
        "flip": "purple",
        "weak": "blue",
        "strong": "orange",
        "normal": "green",
        "analyzing": "yellow",
    }
    return NAMED_COLORS.get(grade_aliases.get(key, key), default or THEME.muted)


def create_font(pygame: Any, size: int, *, bold: bool = False) -> Any:
    """Create a font with useful Chinese fallbacks on common platforms."""

    candidates = (
        "PingFang SC",
        "STHeiti",
        "Songti SC",
        "Songti",
        "Microsoft YaHei",
        "Noto Sans CJK SC",
        "WenQuanYi Micro Hei",
        "Arial Unicode MS",
        "Arial Unicode",
        "Arial",
    )

    def normalized(name: str) -> str:
        return "".join(character for character in name.lower() if character.isalnum())

    available = {normalized(name): name for name in pygame.font.get_fonts()}
    selected = next(
        (available[normalized(name)] for name in candidates if normalized(name) in available),
        None,
    )
    return pygame.font.SysFont(selected, int(size), bold=bold)


def draw_text(
    surface: Any,
    text: Any,
    font: Any,
    color: Color,
    position: Sequence[float],
    *,
    anchor: str = "topleft",
) -> Any:
    """Render text at a named ``pygame.Rect`` anchor and return its rect."""

    image = font.render(str(text), True, color)
    rect = image.get_rect()
    if not hasattr(rect, anchor):
        raise ValueError(f"unknown text anchor: {anchor}")
    setattr(rect, anchor, (round(position[0]), round(position[1])))
    surface.blit(image, rect)
    return rect


def draw_panel(
    pygame: Any,
    surface: Any,
    rect: Any,
    *,
    fill: Color = THEME.panel,
    border: Color = THEME.border,
    radius: int = 12,
    border_width: int = 1,
) -> None:
    pygame.draw.rect(surface, fill, rect, border_radius=radius)
    if border_width:
        pygame.draw.rect(
            surface,
            border,
            rect,
            width=border_width,
            border_radius=radius,
        )


def wrap_text(text: Any, font: Any, max_width: int) -> list[str]:
    """Wrap both whitespace-delimited and Chinese text to a pixel width."""

    source = str(text)
    if not source:
        return [""]
    lines: list[str] = []
    for paragraph in source.splitlines() or [source]:
        current = ""
        # Character wrapping is predictable for Chinese and still behaves well
        # for the short English messages used by the game.
        for char in paragraph:
            candidate = current + char
            if current and font.size(candidate)[0] > max_width:
                lines.append(current.rstrip())
                current = char.lstrip()
            else:
                current = candidate
        lines.append(current)
    return lines or [""]


def draw_progress_bar(
    pygame: Any,
    surface: Any,
    rect: Any,
    fraction: float,
    *,
    color: Color = THEME.cyan,
    background: Color = THEME.panel_alt,
    radius: int = 5,
) -> None:
    value = max(0.0, min(1.0, float(fraction)))
    pygame.draw.rect(surface, background, rect, border_radius=radius)
    if value > 0:
        filled = rect.copy()
        filled.width = max(1, round(rect.width * value))
        pygame.draw.rect(surface, color, filled, border_radius=radius)


def draw_recent_results(
    pygame: Any,
    surface: Any,
    rect: Any,
    results: Iterable[Any],
    *,
    title_font: Any,
    body_font: Any,
    limit: int = 5,
) -> None:
    """Draw the most recent judgement first inside a compact panel."""

    draw_panel(pygame, surface, rect)
    draw_text(
        surface,
        "Recent / 最近判定",
        title_font,
        THEME.text,
        (rect.x + 16, rect.y + 14),
    )
    rows = list(results)[-limit:][::-1]
    if not rows:
        draw_text(
            surface,
            "等待击打…",
            body_font,
            THEME.muted,
            (rect.x + 16, rect.y + 52),
        )
        return
    row_height = max(30, (rect.height - 58) // max(1, limit))
    for index, result in enumerate(rows):
        grade = _field(result, "final_grade", _field(result, "rhythm_grade", "--"))
        combo = _field(result, "combo", 0)
        dt_ms = _field(result, "dt_ms", None)
        color = result_color(_field(result, "color", grade))
        y = rect.y + 50 + index * row_height
        pygame.draw.circle(surface, color, (rect.x + 21, y + 10), 5)
        draw_text(surface, grade, body_font, color, (rect.x + 34, y))
        detail = f"x{combo}"
        if dt_ms is not None:
            try:
                detail += f"  {float(dt_ms):+.0f} ms"
            except (TypeError, ValueError):
                pass
        draw_text(
            surface,
            detail,
            body_font,
            THEME.muted,
            (rect.right - 14, y),
            anchor="topright",
        )


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


__all__ = [
    "Color",
    "NAMED_COLORS",
    "THEME",
    "Theme",
    "create_font",
    "draw_panel",
    "draw_progress_bar",
    "draw_recent_results",
    "draw_text",
    "result_color",
    "wrap_text",
]
