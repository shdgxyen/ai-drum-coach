"""Single source of truth for screen and RGB feedback colors."""

from __future__ import annotations

from collections.abc import Mapping


GREEN = "green"
YELLOW = "yellow"
RED = "red"
PURPLE = "purple"
BLUE = "blue"
ORANGE = "orange"
RAINBOW = "rainbow"
OFF = "off"

COLOR_RGB: Mapping[str, tuple[int, int, int]] = {
    GREEN: (46, 204, 113),
    YELLOW: (241, 196, 15),
    RED: (231, 76, 60),
    PURPLE: (155, 89, 182),
    BLUE: (52, 152, 219),
    ORANGE: (243, 156, 18),
    RAINBOW: (255, 255, 255),
    OFF: (0, 0, 0),
}

GRADE_TO_COLOR: Mapping[str, str] = {
    "PERFECT": GREEN,
    "GOOD": GREEN,
    "OK": YELLOW,
    "MISS": RED,
    "EXTRA": RED,
    "FLIP": PURPLE,
    "WEAK": BLUE,
    "STRONG": ORANGE,
    "UNKNOWN": YELLOW,
}


def normalize_color(color: str) -> str:
    name = str(color).strip().lower()
    if name not in COLOR_RGB:
        raise ValueError(f"unsupported feedback color: {color!r}")
    return name


def rgb_for_color(color: str) -> tuple[int, int, int]:
    return COLOR_RGB[normalize_color(color)]


def color_for_grade(
    final_grade: object,
    *,
    combo: int = 0,
    rainbow_threshold: int | None = None,
) -> str:
    """Map a final grade to the spec color, optionally enabling combo rainbow."""

    value = getattr(final_grade, "final_grade", final_grade)
    grade = str(value or "UNKNOWN").strip().upper()
    success = grade in {"PERFECT", "GOOD"}
    if (
        rainbow_threshold is not None
        and int(rainbow_threshold) > 0
        and int(combo) >= int(rainbow_threshold)
        and success
    ):
        return RAINBOW
    return GRADE_TO_COLOR.get(grade, YELLOW)


get_feedback_color = color_for_grade
grade_to_color = color_for_grade


__all__ = [
    "BLUE",
    "COLOR_RGB",
    "GRADE_TO_COLOR",
    "GREEN",
    "OFF",
    "ORANGE",
    "PURPLE",
    "RAINBOW",
    "RED",
    "YELLOW",
    "color_for_grade",
    "get_feedback_color",
    "grade_to_color",
    "normalize_color",
    "rgb_for_color",
]
