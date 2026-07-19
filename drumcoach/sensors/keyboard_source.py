"""Keyboard-backed hit input used by the hardware-free MVP."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Mapping

from drumcoach.dataio.schema import HitEvent

from .base import InputSource, SensorEvent, monotonic_ms


_INT_KEYS = {
    32: "space",
    49: "1",
    50: "2",
    51: "3",
    102: "f",
    70: "f",
}
_FORCE_KEYS = {"1": "weak", "2": "normal", "3": "strong"}
_DEFAULT_FORCE_PEAKS = {"weak": 200.0, "normal": 1600.0, "strong": 2800.0}


def _normalise_key(key_or_event: object) -> str | None:
    """Translate a pygame event, key code, or friendly string to one key name."""

    # pygame.KEYUP is 769 in pygame 2.  Avoid importing pygame solely to ignore it.
    if getattr(key_or_event, "type", None) == 769:
        return None

    unicode_value = getattr(key_or_event, "unicode", None)
    if isinstance(unicode_value, str) and unicode_value:
        key_or_event = unicode_value
    elif hasattr(key_or_event, "key"):
        key_or_event = getattr(key_or_event, "key")

    if isinstance(key_or_event, int) and not isinstance(key_or_event, bool):
        return _INT_KEYS.get(key_or_event)
    if not isinstance(key_or_event, str):
        return None

    key = key_or_event.strip().lower()
    if key_or_event == " " or key in {"space", "spacebar", "k_space"}:
        return "space"
    return key or None


class KeyboardHitSource(InputSource):
    """Convert MVP control keys into :class:`HitEvent` instances.

    ``1``/``2``/``3`` select weak/normal/strong force, ``F`` toggles the
    simulated wrist flip flag, and Space queues a hit.  The UI may pass either a
    pygame ``KEYDOWN`` event or a plain string to :meth:`handle_key`.
    """

    def __init__(
        self,
        *,
        default_force: str = "normal",
        default_flip: bool = False,
        pad: str = "center",
        force_peaks: Mapping[str, float] | None = None,
        clock: Callable[[], int] = monotonic_ms,
    ) -> None:
        super().__init__()
        self.pad = str(pad or "center")
        self._clock = clock
        self._force_peaks = dict(_DEFAULT_FORCE_PEAKS)
        if force_peaks:
            self._force_peaks.update(
                {str(key).lower(): float(value) for key, value in force_peaks.items()}
            )
        self._queue: deque[HitEvent] = deque()
        self._default_force = self._validate_force(default_force)
        self._default_flip = bool(default_flip)
        self.force_level = self._default_force
        self.flip_enabled = self._default_flip

    @staticmethod
    def _validate_force(force_level: str) -> str:
        force = str(force_level).lower()
        if force not in {"weak", "normal", "strong"}:
            raise ValueError("force_level must be weak, normal, or strong")
        return force

    def set_force(self, force_level: str) -> str:
        self.force_level = self._validate_force(force_level)
        return self.force_level

    def toggle_flip(self) -> bool:
        self.flip_enabled = not self.flip_enabled
        return self.flip_enabled

    def reset(self) -> None:
        self.force_level = self._default_force
        self.flip_enabled = self._default_flip
        self._queue.clear()

    def emit_hit(self, ts_ms: int | None = None) -> HitEvent:
        """Queue and return a hit using the current simulated controls."""

        timestamp = int(self._clock() if ts_ms is None else ts_ms)
        raw = {
            "simulated_flip": self.flip_enabled,
            "simulated_force": self.force_level,
        }
        hit = HitEvent(
            ts_ms=timestamp,
            source="keyboard",
            pad=self.pad,
            peak=self._force_peaks.get(self.force_level),
            force_level=self.force_level,
            raw=raw,
        )
        self._queue.append(hit)
        return hit

    def handle_key(self, key_or_event: object, ts_ms: int | None = None) -> HitEvent | None:
        """Apply a key press, returning a hit only for Space.

        Returned hits remain queued and are drained by :meth:`poll`; callers
        should either consume the return value or the polling result, not both.
        """

        key = _normalise_key(key_or_event)
        if key in _FORCE_KEYS:
            self.set_force(_FORCE_KEYS[key])
            return None
        if key == "f":
            self.toggle_flip()
            return None
        if key == "space":
            return self.emit_hit(ts_ms)
        return None

    # Friendly aliases for UI integrations.
    process_key = handle_key
    process_event = handle_key

    def poll(self, now_ms: int | None = None) -> list[SensorEvent]:
        del now_ms
        events = list(self._queue)
        self._queue.clear()
        return events

    def close(self) -> None:
        self._queue.clear()
        super().close()


__all__ = ["KeyboardHitSource"]
