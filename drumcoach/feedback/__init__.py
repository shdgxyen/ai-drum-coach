"""Screen/LED color mapping and optional serial output."""

from .colors import COLOR_RGB, GRADE_TO_COLOR, color_for_grade, rgb_for_color
from .led import LEDController, LedCommand, NullLEDController, build_led_command
from .serial_led import SerialLEDController

__all__ = [
    "COLOR_RGB",
    "GRADE_TO_COLOR",
    "LEDController",
    "LedCommand",
    "NullLEDController",
    "SerialLEDController",
    "build_led_command",
    "color_for_grade",
    "rgb_for_color",
]
