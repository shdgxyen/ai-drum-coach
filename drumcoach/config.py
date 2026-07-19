"""Typed YAML configuration for the AI Drum Coach MVP."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from math import isfinite
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

import yaml


DEFAULT_SETTINGS_PATH = (
    Path(__file__).resolve().parent.parent / "config" / "settings.yaml"
)


@dataclass(frozen=True)
class AppConfig:
    title: str = "AI Drum Coach"
    width: int = 1000
    height: int = 700
    fps: int = 60


@dataclass(frozen=True)
class GameConfig:
    bpm: float = 100.0
    note_count: int = 32
    max_hit_window_ms: float = 180.0
    perfect_ms: float = 50.0
    good_ms: float = 100.0
    ok_ms: float = 150.0
    scroll_time_ms: float = 2000.0

    def __post_init__(self) -> None:
        if self.bpm <= 0:
            raise ValueError("game.bpm must be greater than zero")
        if self.note_count < 0:
            raise ValueError("game.note_count must not be negative")
        if not 0 <= self.perfect_ms <= self.good_ms <= self.ok_ms:
            raise ValueError(
                "timing windows must satisfy 0 <= perfect <= good <= ok"
            )
        if self.max_hit_window_ms < self.ok_ms:
            raise ValueError("max_hit_window_ms must be at least ok_ms")
        if self.scroll_time_ms <= 0:
            raise ValueError("game.scroll_time_ms must be greater than zero")


@dataclass(frozen=True)
class ForceConfig:
    peak_min: float = 100.0
    peak_max: float = 3000.0
    weak_threshold: float = 0.30
    strong_threshold: float = 0.85

    def __post_init__(self) -> None:
        if self.peak_max <= self.peak_min:
            raise ValueError("force.peak_max must be greater than peak_min")
        if not 0 <= self.weak_threshold <= self.strong_threshold <= 1:
            raise ValueError(
                "force thresholds must satisfy 0 <= weak <= strong <= 1"
            )


@dataclass(frozen=True)
class PostureConfig:
    imu_window_before_ms: float = 300.0
    imu_window_after_ms: float = 100.0
    wrist_flip_roll_delta_deg: float = 25.0
    wrist_flip_strong_delta_deg: float = 35.0
    gyro_flip_threshold_dps: float | None = 250.0

    def __post_init__(self) -> None:
        if self.imu_window_before_ms < 0 or self.imu_window_after_ms < 0:
            raise ValueError("posture IMU windows must not be negative")
        if not (
            0
            <= self.wrist_flip_roll_delta_deg
            <= self.wrist_flip_strong_delta_deg
        ):
            raise ValueError("posture flip thresholds are out of order")
        if self.gyro_flip_threshold_dps is not None and (
            isinstance(self.gyro_flip_threshold_dps, bool)
            or not isinstance(self.gyro_flip_threshold_dps, (int, float))
            or not isfinite(float(self.gyro_flip_threshold_dps))
            or self.gyro_flip_threshold_dps < 0
        ):
            raise ValueError("posture.gyro_flip_threshold_dps must be non-negative")


@dataclass(frozen=True)
class SerialConfig:
    baudrate: int = 115200
    timeout_s: float = 0.01

    def __post_init__(self) -> None:
        if self.baudrate <= 0:
            raise ValueError("serial.baudrate must be greater than zero")
        if self.timeout_s < 0:
            raise ValueError("serial.timeout_s must not be negative")


def _default_colors() -> Dict[str, str]:
    return {
        "perfect": "green",
        "good": "green",
        "ok": "yellow",
        "miss": "red",
        "flip": "purple",
        "weak": "blue",
        "strong": "orange",
    }


@dataclass(frozen=True)
class FeedbackConfig:
    colors: Mapping[str, str] = field(default_factory=_default_colors)

    def color_for(self, grade: str) -> str:
        """Return a configured color, falling back to yellow."""

        return self.colors.get(grade.lower(), "yellow")


@dataclass(frozen=True)
class Settings:
    app: AppConfig = field(default_factory=AppConfig)
    game: GameConfig = field(default_factory=GameConfig)
    force: ForceConfig = field(default_factory=ForceConfig)
    posture: PostureConfig = field(default_factory=PostureConfig)
    serial: SerialConfig = field(default_factory=SerialConfig)
    feedback: FeedbackConfig = field(default_factory=FeedbackConfig)

    @classmethod
    def from_mapping(cls, data: Optional[Mapping[str, Any]]) -> "Settings":
        data = data or {}
        if not isinstance(data, Mapping):
            raise TypeError("settings root must be a mapping")

        def section(name: str) -> Dict[str, Any]:
            value = data.get(name, {})
            if value is None:
                return {}
            if not isinstance(value, Mapping):
                raise TypeError(f"settings section {name!r} must be a mapping")
            return dict(value)

        feedback_data = section("feedback")
        colors = _default_colors()
        configured_colors = feedback_data.get("colors", {})
        if configured_colors is not None:
            if not isinstance(configured_colors, Mapping):
                raise TypeError("feedback.colors must be a mapping")
            colors.update(
                {str(key).lower(): str(value) for key, value in configured_colors.items()}
            )

        return cls(
            app=AppConfig(**section("app")),
            game=GameConfig(**section("game")),
            force=ForceConfig(**section("force")),
            posture=PostureConfig(**section("posture")),
            serial=SerialConfig(**section("serial")),
            feedback=FeedbackConfig(colors=colors),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_settings(path: str | Path | None = None) -> Settings:
    """Load typed settings from YAML.

    When ``path`` is omitted, ``config/settings.yaml`` is used if it exists;
    package defaults keep the module usable in an installed/minimal context.
    An explicitly supplied missing path is always an error.
    """

    settings_path = DEFAULT_SETTINGS_PATH if path is None else Path(path).expanduser()
    if not settings_path.exists():
        if path is None:
            return Settings()
        raise FileNotFoundError(settings_path)

    with settings_path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle) or {}
    return Settings.from_mapping(payload)


# Early prototypes used ``load_config``; keep it as an explicit compatibility
# alias while making ``load_settings`` the preferred public API.
load_config = load_settings


__all__ = [
    "AppConfig",
    "DEFAULT_SETTINGS_PATH",
    "FeedbackConfig",
    "ForceConfig",
    "GameConfig",
    "PostureConfig",
    "SerialConfig",
    "Settings",
    "load_config",
    "load_settings",
]
