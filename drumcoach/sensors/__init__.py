"""Hardware-independent input source API."""

from .base import HitEvent, ImuEvent, InputSource, SensorEvent, StatusEvent, monotonic_ms
from .keyboard_source import KeyboardHitSource
from .serial_source import SerialHitSource, parse_serial_line
from .simulator import SimulatorHitSource, SimulatorSource

__all__ = [
    "HitEvent",
    "ImuEvent",
    "InputSource",
    "KeyboardHitSource",
    "SensorEvent",
    "SerialHitSource",
    "SimulatorHitSource",
    "SimulatorSource",
    "StatusEvent",
    "monotonic_ms",
    "parse_serial_line",
]
