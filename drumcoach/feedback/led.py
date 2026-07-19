"""LED feedback protocol and a no-hardware controller."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
import json
from typing import Any

from .colors import RAINBOW, color_for_grade, normalize_color


LED_EFFECTS = frozenset({"solid", "flash", "pulse", "rainbow", "off"})


@dataclass(frozen=True, slots=True)
class LedCommand:
    color: str
    effect: str = "flash"
    duration_ms: int = 120
    reason: str | None = None

    def __post_init__(self) -> None:
        normalized_color = normalize_color(self.color)
        normalized_effect = str(self.effect).strip().lower()
        if normalized_effect not in LED_EFFECTS:
            raise ValueError(f"unsupported LED effect: {self.effect!r}")
        if int(self.duration_ms) < 0:
            raise ValueError("duration_ms cannot be negative")
        object.__setattr__(self, "color", normalized_color)
        object.__setattr__(self, "effect", normalized_effect)
        object.__setattr__(self, "duration_ms", int(self.duration_ms))

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "cmd": "led",
            "color": self.color,
            "effect": self.effect,
            "duration_ms": self.duration_ms,
        }
        if self.reason:
            payload["reason"] = self.reason
        return payload

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), ensure_ascii=False, separators=(",", ":"))


def build_led_command(
    color: str,
    effect: str = "flash",
    duration_ms: int = 120,
    reason: str | None = None,
) -> dict[str, Any]:
    return LedCommand(color, effect, duration_ms, reason).as_dict()


class LEDController(ABC):
    """Transport-neutral LED controller."""

    @abstractmethod
    def send(self, command: LedCommand | dict[str, Any]) -> bool:
        """Send one command and report whether the transport accepted it."""

    def set_color(self, color: str, duration_ms: int = 0) -> bool:
        return self.send(LedCommand(color, "solid", duration_ms))

    def flash(self, color: str, duration_ms: int = 120, reason: str | None = None) -> bool:
        return self.send(LedCommand(color, "flash", duration_ms, reason))

    def pulse(self, color: str, duration_ms: int = 300, reason: str | None = None) -> bool:
        return self.send(LedCommand(color, "pulse", duration_ms, reason))

    def rainbow(self, duration_ms: int = 500, reason: str | None = "combo") -> bool:
        return self.send(LedCommand(RAINBOW, "rainbow", duration_ms, reason))

    def send_feedback(
        self,
        final_grade: object,
        *,
        combo: int = 0,
        rainbow_threshold: int | None = None,
        duration_ms: int = 120,
    ) -> bool:
        color = color_for_grade(
            final_grade, combo=combo, rainbow_threshold=rainbow_threshold
        )
        effect = "rainbow" if color == RAINBOW else ("pulse" if color == "purple" else "flash")
        reason = str(getattr(final_grade, "final_grade", final_grade)).lower()
        return self.send(LedCommand(color, effect, duration_ms, reason))

    def close(self) -> None:
        return None

    def __enter__(self) -> "LEDController":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


class NullLEDController(LEDController):
    """No-op transport that records commands for the MVP and unit tests."""

    def __init__(self, *, record: bool = True) -> None:
        self.record = bool(record)
        self.commands: list[LedCommand] = []

    @property
    def last_command(self) -> LedCommand | None:
        return self.commands[-1] if self.commands else None

    def send(self, command: LedCommand | dict[str, Any]) -> bool:
        if isinstance(command, dict):
            command = LedCommand(
                color=command.get("color", "off"),
                effect=command.get("effect", "flash"),
                duration_ms=command.get("duration_ms", 120),
                reason=command.get("reason"),
            )
        if self.record:
            self.commands.append(command)
        return True


LEDFeedback = LEDController
NullLED = NullLEDController


__all__ = [
    "LEDController",
    "LEDFeedback",
    "LED_EFFECTS",
    "LedCommand",
    "NullLED",
    "NullLEDController",
    "build_led_command",
]
