"""Fault-tolerant JSON Lines input for a future ESP32 sensor bridge."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
import json
import math
from numbers import Real
from typing import Any

from drumcoach.dataio.schema import HitEvent, ImuEvent

from .base import InputSource, SensorEvent, StatusEvent


_IMU_FIELDS = ("roll", "pitch", "yaw", "gx", "gy", "gz", "ax", "ay", "az")
_MAX_LINE_BYTES = 65_536


def _finite_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, Real):
        converted = float(value)
    elif isinstance(value, str):
        try:
            converted = float(value.strip())
        except (TypeError, ValueError):
            return None
    else:
        return None
    return converted if math.isfinite(converted) else None


def _timestamp(value: object) -> int | None:
    converted = _finite_float(value)
    if converted is None or converted < 0 or not converted.is_integer():
        return None
    return int(converted)


def parse_serial_line(line: bytes | bytearray | memoryview | str) -> SensorEvent | None:
    """Parse one ESP32 JSONL record.

    Blank, malformed, oversized, unknown, or structurally invalid records return
    ``None`` instead of raising.  Numeric sensor fields that are individually
    invalid become ``None`` while the otherwise useful event is retained.
    """

    if isinstance(line, (bytes, bytearray, memoryview)):
        raw_bytes = bytes(line)
        if len(raw_bytes) > _MAX_LINE_BYTES:
            return None
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return None
    elif isinstance(line, str):
        if len(line.encode("utf-8", errors="ignore")) > _MAX_LINE_BYTES:
            return None
        text = line
    else:
        return None

    text = text.strip()
    if not text:
        return None
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None

    event_type = payload.get("type")
    if not isinstance(event_type, str):
        return None
    event_type = event_type.strip().lower()
    ts_ms = _timestamp(payload.get("ts_ms"))
    if ts_ms is None:
        return None

    if event_type == "hit":
        pad_value = payload.get("pad", "center")
        pad = pad_value.strip() if isinstance(pad_value, str) else "center"
        if not pad:
            pad = "center"
        force_value = payload.get("force_level")
        force_level = force_value.strip().lower() if isinstance(force_value, str) else None
        if force_level not in {"weak", "normal", "strong"}:
            force_level = None
        return HitEvent(
            ts_ms=ts_ms,
            source="serial",
            pad=pad,
            peak=_finite_float(payload.get("peak")),
            force_level=force_level,
            raw=dict(payload),
        )

    if event_type == "imu":
        values = {field: _finite_float(payload.get(field)) for field in _IMU_FIELDS}
        return ImuEvent(ts_ms=ts_ms, raw=dict(payload), **values)

    if event_type == "status":
        message = payload.get("message", "")
        if not isinstance(message, str):
            message = str(message)
        return StatusEvent(
            ts_ms=ts_ms,
            message=message,
            source="serial",
            raw=dict(payload),
        )

    return None


# Backwards-friendly names for direct parser imports.
parse_line = parse_serial_line
parse_serial_message = parse_serial_line


class SerialHitSource(InputSource):
    """Non-blocking serial source with lazy ``pyserial`` loading.

    Connection and read failures are saved in :attr:`last_error` and yield no
    events by default.  Set ``raise_on_error=True`` for command-line diagnostics
    that should fail fast.  Tests may inject a serial-like object or factory.
    """

    def __init__(
        self,
        port: str,
        baudrate: int = 115200,
        timeout_s: float = 0.01,
        *,
        serial_instance: object | None = None,
        serial_factory: Callable[..., object] | None = None,
        max_lines_per_poll: int = 128,
        raise_on_error: bool = False,
    ) -> None:
        super().__init__()
        self.port = str(port)
        self.baudrate = int(baudrate)
        self.timeout_s = float(timeout_s)
        self.max_lines_per_poll = max(1, int(max_lines_per_poll))
        self.raise_on_error = bool(raise_on_error)
        self._serial = serial_instance
        self._serial_factory = serial_factory
        self._open_attempted = serial_instance is not None
        self.last_error: Exception | None = None
        self.invalid_line_count = 0
        self.lines_read = 0
        self.last_write_payload: bytes | None = None
        self._device_origin_ms: int | None = None
        self._session_origin_ms: int | None = None
        self._last_device_ts_ms: int | None = None

    @property
    def connected(self) -> bool:
        if self._serial is None:
            return False
        return bool(getattr(self._serial, "is_open", True))

    @property
    def serial(self) -> object | None:
        """The underlying serial object, exposed for an optional shared LED link."""

        return self._serial

    @staticmethod
    def _default_factory() -> Callable[..., object]:
        try:
            import serial  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - depends on local extras
            raise RuntimeError(
                "Serial mode requires pyserial; install it with 'pip install pyserial'."
            ) from exc
        return serial.Serial

    def start(self) -> "SerialHitSource":
        self.last_error = None
        self.reset_timebase()
        try:
            if self._serial is None:
                factory = self._serial_factory or self._default_factory()
                self._serial = factory(
                    port=self.port,
                    baudrate=self.baudrate,
                    timeout=self.timeout_s,
                )
            elif not self.connected and hasattr(self._serial, "open"):
                self._serial.open()
            self._open_attempted = True
            super().start()
        except Exception as exc:  # hardware errors must not take down keyboard mode
            self._open_attempted = True
            self.last_error = exc
            self._running = False
            if self.raise_on_error:
                raise
        return self

    def reconnect(self) -> bool:
        self.close()
        self._serial = None
        self._open_attempted = False
        self.start()
        return self.connected

    def reset_timebase(self) -> None:
        """Forget the ESP uptime to game-session timestamp mapping."""

        self._device_origin_ms = None
        self._session_origin_ms = None
        self._last_device_ts_ms = None

    reset = reset_timebase

    def sync_timebase(self, device_ts_ms: int, session_ts_ms: int) -> None:
        """Explicitly anchor an ESP uptime value to the current game clock."""

        self._device_origin_ms = int(device_ts_ms)
        self._session_origin_ms = max(0, int(session_ts_ms))
        self._last_device_ts_ms = int(device_ts_ms)

    def _map_time(self, event: SensorEvent, session_now_ms: int) -> SensorEvent:
        device_ts_ms = int(event.ts_ms)
        # A backward jump indicates ESP reset/reboot (or a millis counter wrap).
        if (
            self._last_device_ts_ms is not None
            and device_ts_ms < self._last_device_ts_ms
        ):
            self.reset_timebase()
        if self._device_origin_ms is None or self._session_origin_ms is None:
            self.sync_timebase(device_ts_ms, session_now_ms)
        assert self._device_origin_ms is not None
        assert self._session_origin_ms is not None
        self._last_device_ts_ms = device_ts_ms
        mapped_ts_ms = max(
            0,
            self._session_origin_ms + device_ts_ms - self._device_origin_ms,
        )
        # ``raw`` still contains the unmodified ESP32 ts_ms for diagnostics.
        return replace(event, ts_ms=mapped_ts_ms)

    def poll(self, now_ms: int | None = None) -> list[SensorEvent]:
        if not self.connected:
            if not self._open_attempted:
                self.start()
            if not self.connected:
                return []

        events: list[SensorEvent] = []
        assert self._serial is not None
        try:
            for _ in range(self.max_lines_per_poll):
                waiting = getattr(self._serial, "in_waiting", None)
                if waiting is not None and int(waiting) <= 0:
                    break
                line = self._serial.readline()
                if not line:
                    break
                self.lines_read += 1
                event = parse_serial_line(line)
                if event is None:
                    self.invalid_line_count += 1
                else:
                    # Without an explicit game clock, use a relative clock whose
                    # first device event is zero rather than leaking ESP uptime.
                    session_now = 0 if now_ms is None else max(0, int(now_ms))
                    events.append(self._map_time(event, session_now))
        except Exception as exc:
            self.last_error = exc
            self._running = False
            if self.raise_on_error:
                raise
        return events

    def write_json(self, payload: Mapping[str, Any] | object) -> bool:
        """Write one UTF-8 JSONL command over this source's shared connection.

        LED feedback can use this path without trying to open the same COM/TTY
        port a second time.  Like reads, serialization and transport failures
        are captured in :attr:`last_error` unless ``raise_on_error`` is enabled.
        """

        try:
            if not isinstance(payload, Mapping):
                converter = getattr(payload, "as_dict", None)
                if not callable(converter):
                    raise TypeError("payload must be a mapping or expose as_dict()")
                payload = converter()
            encoded = (
                json.dumps(dict(payload), ensure_ascii=False, separators=(",", ":"))
                + "\n"
            ).encode("utf-8")
            if not self.connected:
                self.start()
            if not self.connected or self._serial is None:
                return False
            writer = getattr(self._serial, "write", None)
            if not callable(writer):
                raise TypeError("serial transport has no write() method")
            writer(encoded)
            self.last_write_payload = encoded
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = exc
            if self.raise_on_error:
                raise
            return False

    send_json = write_json

    def close(self) -> None:
        serial_object = self._serial
        if serial_object is not None and hasattr(serial_object, "close"):
            try:
                serial_object.close()
            except Exception as exc:
                self.last_error = exc
                if self.raise_on_error:
                    raise
        super().close()
        self.reset_timebase()


__all__ = [
    "SerialHitSource",
    "parse_line",
    "parse_serial_line",
    "parse_serial_message",
]
