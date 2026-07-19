"""Chart data model, YAML loading, and deterministic practice generation."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Sequence, Tuple

import yaml


@dataclass(frozen=True, order=True)
class Note:
    """One immutable note on a game-relative millisecond timeline."""

    time_ms: float
    note_id: int
    lane: str = "center"
    accent: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.time_ms, bool) or not isinstance(self.time_ms, (int, float)):
            raise TypeError("note time_ms must be a number")
        if not isfinite(float(self.time_ms)) or self.time_ms < 0:
            raise ValueError("note time_ms must be finite and non-negative")
        if isinstance(self.note_id, bool) or not isinstance(self.note_id, int):
            raise TypeError("note_id must be an integer")
        if self.note_id < 0:
            raise ValueError("note_id must not be negative")
        if not self.lane:
            raise ValueError("note lane must not be empty")

    @property
    def id(self) -> int:
        """Convenience alias used by rendering code."""

        return self.note_id

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.note_id,
            "time_ms": self.time_ms,
            "lane": self.lane,
            "accent": self.accent,
        }


ChartNote = Note


@dataclass(frozen=True)
class Chart:
    name: str
    bpm: float
    notes: Tuple[Note, ...]
    beats_per_bar: int = 4
    note_unit: str = "quarter"

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("chart name must not be empty")
        if isinstance(self.bpm, bool) or not isinstance(self.bpm, (int, float)):
            raise TypeError("chart bpm must be a number")
        if not isfinite(float(self.bpm)) or self.bpm <= 0:
            raise ValueError("chart bpm must be finite and greater than zero")
        if self.beats_per_bar <= 0:
            raise ValueError("beats_per_bar must be greater than zero")
        if not self.note_unit:
            raise ValueError("note_unit must not be empty")

        notes = tuple(self.notes)
        if notes != self.notes:
            object.__setattr__(self, "notes", notes)
        ids = [note.note_id for note in notes]
        if len(ids) != len(set(ids)):
            raise ValueError("chart note ids must be unique")
        times = [note.time_ms for note in notes]
        if times != sorted(times):
            raise ValueError("chart notes must be sorted by time_ms")

    @property
    def duration_ms(self) -> float:
        return float(self.notes[-1].time_ms) if self.notes else 0.0

    @property
    def interval_ms(self) -> float:
        return 60000.0 / float(self.bpm)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "bpm": self.bpm,
            "beats_per_bar": self.beats_per_bar,
            "note_unit": self.note_unit,
            "notes": [note.to_dict() for note in self.notes],
        }


def _parse_notes(items: Sequence[Mapping[str, Any]]) -> Tuple[Note, ...]:
    parsed = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise TypeError(f"chart note {index} must be a mapping")
        if "time_ms" not in item:
            raise ValueError(f"chart note {index} is missing time_ms")
        note_id = item.get("note_id", item.get("id", index))
        parsed.append(
            Note(
                note_id=int(note_id),
                time_ms=float(item["time_ms"]),
                lane=str(item.get("lane", "center")),
                accent=bool(item.get("accent", False)),
            )
        )
    parsed.sort(key=lambda note: (note.time_ms, note.note_id))
    return tuple(parsed)


def chart_from_mapping(data: Mapping[str, Any]) -> Chart:
    if not isinstance(data, Mapping):
        raise TypeError("chart root must be a mapping")
    notes_data = data.get("notes", [])
    if notes_data is None:
        notes_data = []
    if isinstance(notes_data, (str, bytes)) or not isinstance(notes_data, Sequence):
        raise TypeError("chart notes must be a sequence")
    return Chart(
        name=str(data.get("name", "practice")),
        bpm=float(data.get("bpm", 100)),
        beats_per_bar=int(data.get("beats_per_bar", 4)),
        note_unit=str(data.get("note_unit", "quarter")),
        notes=_parse_notes(notes_data),
    )


def load_chart(path: str | Path) -> Chart:
    """Load and validate a chart from a YAML file."""

    chart_path = Path(path).expanduser()
    with chart_path.open("r", encoding="utf-8") as handle:
        payload = yaml.safe_load(handle) or {}
    return chart_from_mapping(payload)


load_chart_yaml = load_chart


def generate_chart(
    bpm: float = 100,
    note_count: int = 32,
    *,
    name: str = "generated_quarters",
    beats_per_bar: int = 4,
    lane: str = "center",
) -> Chart:
    """Generate ``note_count`` evenly spaced quarter notes.

    Times are rounded only beyond microsecond precision to keep YAML/log output
    readable while remaining deterministic for BPM values with repeating
    decimal intervals.
    """

    bpm = float(bpm)
    if not isfinite(bpm) or bpm <= 0:
        raise ValueError("bpm must be finite and greater than zero")
    if isinstance(note_count, bool) or not isinstance(note_count, int):
        raise TypeError("note_count must be an integer")
    if note_count < 0:
        raise ValueError("note_count must not be negative")
    if beats_per_bar <= 0:
        raise ValueError("beats_per_bar must be greater than zero")

    interval_ms = 60000.0 / bpm
    notes = tuple(
        Note(
            note_id=index,
            time_ms=round(index * interval_ms, 6),
            lane=lane,
            accent=index % beats_per_bar == 0,
        )
        for index in range(note_count)
    )
    return Chart(
        name=name,
        bpm=bpm,
        beats_per_bar=beats_per_bar,
        note_unit="quarter",
        notes=notes,
    )


generate_basic_chart = generate_chart


def load_or_generate_chart(
    chart_path: str | Path | None = None,
    *,
    bpm: float = 100,
    note_count: int = 32,
) -> Chart:
    return (
        load_chart(chart_path)
        if chart_path is not None
        else generate_chart(bpm=bpm, note_count=note_count)
    )


__all__ = [
    "Chart",
    "ChartNote",
    "Note",
    "chart_from_mapping",
    "generate_basic_chart",
    "generate_chart",
    "load_chart",
    "load_chart_yaml",
    "load_or_generate_chart",
]
