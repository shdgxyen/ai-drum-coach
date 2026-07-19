"""Persistent, append-only session logging for AI Drum Coach.

The logger intentionally accepts dataclasses, dictionaries, and ordinary Python
objects.  This keeps the data boundary stable while the sensor and judgement
implementations evolve.
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Any, Mapping


def _json_value(value: Any) -> Any:
    """Convert common project values into strict JSON-compatible values."""

    if is_dataclass(value):
        return {str(key): _json_value(item) for key, item in asdict(value).items()}
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "value") and isinstance(value.value, (str, int, float, bool)):
        return value.value
    if hasattr(value, "__dict__"):
        return {
            str(key): _json_value(item)
            for key, item in vars(value).items()
            if not key.startswith("_")
        }
    return str(value)


class SessionLogger:
    """Write one JSONL event stream and one JSON summary for a training round.

    Event writes are flushed immediately so a power loss only risks the current
    line.  The summary is written atomically via ``os.replace``.
    """

    def __init__(
        self,
        log_dir: str | Path = "data/logs",
        session_id: str | None = None,
        *,
        metadata: Mapping[str, Any] | None = None,
        now: datetime | None = None,
    ) -> None:
        self.log_dir = Path(log_dir).expanduser()
        self.log_dir.mkdir(parents=True, exist_ok=True)
        stamp = now or datetime.now()
        base_id = session_id or stamp.strftime("%Y%m%d_%H%M%S")
        self.session_id = self._available_session_id(str(base_id))
        self.metadata = dict(metadata or {})
        self.events_path = self.log_dir / f"session_{self.session_id}_events.jsonl"
        self.summary_path = self.log_dir / f"session_{self.session_id}_summary.json"
        self._events_file = self.events_path.open("a", encoding="utf-8")
        self._closed = False
        self.event_count = 0

    def _available_session_id(self, base_id: str) -> str:
        """Avoid overwriting rounds that start during the same second."""

        candidate = base_id
        suffix = 2
        while (
            (self.log_dir / f"session_{candidate}_events.jsonl").exists()
            or (self.log_dir / f"session_{candidate}_summary.json").exists()
        ):
            candidate = f"{base_id}_{suffix}"
            suffix += 1
        return candidate

    @property
    def closed(self) -> bool:
        return self._closed

    def log_event(
        self,
        result: Any,
        hit_event: Any | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        """Append a judgement to the JSONL file and return the stored record."""

        if self._closed:
            raise RuntimeError("cannot log to a closed SessionLogger")

        record: dict[str, Any] = {"session_id": self.session_id}
        result_data = _json_value(result)
        if isinstance(result_data, dict):
            record.update(result_data)
        else:
            record["result"] = result_data
        record["session_id"] = self.session_id

        if hit_event is not None:
            event_data = _json_value(hit_event)
            if isinstance(event_data, dict):
                # Stable training fields stay flat; unknown/raw values remain
                # available without overwriting the judgement.
                for key in ("source", "pad", "peak", "force_level", "raw"):
                    if key in event_data and key not in record:
                        record[key] = event_data[key]
                if "hit_ts_ms" not in record and "ts_ms" in event_data:
                    record["hit_ts_ms"] = event_data["ts_ms"]
            else:
                record["hit_event"] = event_data

        record.update({str(key): _json_value(value) for key, value in extra.items()})
        self._events_file.write(
            json.dumps(_json_value(record), ensure_ascii=False, allow_nan=False) + "\n"
        )
        self._events_file.flush()
        self.event_count += 1
        return record

    # Clear aliases make the logger convenient from session/UI code and keep a
    # small backwards-compatible surface for early prototypes.
    log_result = log_event
    append = log_event

    def write_summary(self, summary: Any, **extra: Any) -> dict[str, Any]:
        """Atomically write the final session summary and return its payload."""

        payload_data = _json_value(summary)
        payload: dict[str, Any] = {"session_id": self.session_id}
        if isinstance(payload_data, dict):
            payload.update(payload_data)
        else:
            payload["summary"] = payload_data
        payload["session_id"] = self.session_id
        for key, value in self.metadata.items():
            payload.setdefault(str(key), _json_value(value))
        payload.update({str(key): _json_value(value) for key, value in extra.items()})
        payload.setdefault("event_count", self.event_count)

        fd, temp_name = tempfile.mkstemp(
            prefix=f".{self.summary_path.name}.",
            suffix=".tmp",
            dir=self.log_dir,
            text=True,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.summary_path)
        except Exception:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
            raise
        return payload

    finalize = write_summary

    def close(self) -> None:
        if not self._closed:
            self._events_file.close()
            self._closed = True

    def __enter__(self) -> "SessionLogger":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


# Friendlier name for callers that do not need to distinguish logger types.
SessionLog = SessionLogger


__all__ = ["SessionLog", "SessionLogger"]
