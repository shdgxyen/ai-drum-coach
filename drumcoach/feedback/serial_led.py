"""JSONL LED controller for an ESP32, with lazy optional pyserial import."""

from __future__ import annotations

from collections.abc import Callable
import json
from typing import Any

from .led import LEDController, LedCommand


class SerialLEDController(LEDController):
    def __init__(
        self,
        port: str | None = None,
        baudrate: int = 115200,
        timeout_s: float = 0.01,
        *,
        serial_instance: object | None = None,
        serial_factory: Callable[..., object] | None = None,
        close_shared: bool = False,
        raise_on_error: bool = False,
    ) -> None:
        self.port = str(port) if port is not None else None
        self.baudrate = int(baudrate)
        self.timeout_s = float(timeout_s)
        self._serial = serial_instance
        self._serial_factory = serial_factory
        self._owns_serial = serial_instance is None or bool(close_shared)
        self.raise_on_error = bool(raise_on_error)
        self.last_error: Exception | None = None
        self.last_payload: bytes | None = None

    @property
    def connected(self) -> bool:
        return self._serial is not None and bool(getattr(self._serial, "is_open", True))

    @staticmethod
    def _default_factory() -> Callable[..., object]:
        try:
            import serial  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - local optional dependency
            raise RuntimeError(
                "Serial LED output requires pyserial; install it with 'pip install pyserial'."
            ) from exc
        return serial.Serial

    def start(self) -> "SerialLEDController":
        self.last_error = None
        try:
            if self._serial is None:
                if not self.port:
                    raise ValueError("port is required when no shared serial object is supplied")
                factory = self._serial_factory or self._default_factory()
                self._serial = factory(
                    port=self.port,
                    baudrate=self.baudrate,
                    timeout=self.timeout_s,
                )
            elif not self.connected and hasattr(self._serial, "open"):
                self._serial.open()
        except Exception as exc:
            self.last_error = exc
            if self.raise_on_error:
                raise
        return self

    @staticmethod
    def _payload(command: LedCommand | dict[str, Any]) -> dict[str, Any]:
        if isinstance(command, LedCommand):
            return command.as_dict()
        payload = dict(command)
        payload.setdefault("cmd", "led")
        if payload.get("cmd") != "led":
            raise ValueError("SerialLEDController only accepts LED commands")
        # Run dict inputs through validation and stable protocol field ordering.
        return LedCommand(
            color=payload.get("color", "off"),
            effect=payload.get("effect", "flash"),
            duration_ms=payload.get("duration_ms", 120),
            reason=payload.get("reason"),
        ).as_dict()

    def send(self, command: LedCommand | dict[str, Any]) -> bool:
        try:
            payload = self._payload(command)
            encoded = (
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
            ).encode("utf-8")
            if not self.connected:
                self.start()
            if not self.connected or self._serial is None:
                return False
            shared_writer = getattr(self._serial, "write_json", None)
            if callable(shared_writer):
                if not shared_writer(payload):
                    shared_error = getattr(self._serial, "last_error", None)
                    if shared_error is not None:
                        raise shared_error
                    return False
            else:
                self._serial.write(encoded)
            self.last_payload = encoded
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = exc
            if self.raise_on_error:
                raise
            return False

    send_command = send

    def close(self) -> None:
        if self._owns_serial and self._serial is not None and hasattr(self._serial, "close"):
            try:
                self._serial.close()
            except Exception as exc:
                self.last_error = exc
                if self.raise_on_error:
                    raise


SerialLedController = SerialLEDController
SerialLED = SerialLEDController


__all__ = ["SerialLED", "SerialLEDController", "SerialLedController"]
