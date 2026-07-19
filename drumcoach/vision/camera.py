"""Lazy OpenCV camera wrapper used by the optional vision pipeline."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import importlib.util
import time
from typing import Any


class CameraError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class CameraFrame:
    image: Any
    ts_ms: int
    frame_index: int


class CameraSource:
    """Open and poll a UVC camera without importing OpenCV at module import time."""

    def __init__(
        self,
        camera_index: int | str = 0,
        *,
        width: int | None = None,
        height: int | None = None,
        fps: float | None = None,
        backend: int | None = None,
        capture_factory: Callable[..., object] | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.fps = fps
        self.backend = backend
        self._capture_factory = capture_factory
        self._clock = clock
        self._capture: object | None = None
        self._origin_s: float | None = None
        self._frame_index = 0
        self.last_error: Exception | None = None

    @staticmethod
    def available() -> bool:
        return importlib.util.find_spec("cv2") is not None

    @staticmethod
    def _opencv() -> Any:
        try:
            import cv2  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - optional local dependency
            raise CameraError(
                "Camera mode requires OpenCV (cv2); install the vision extras with "
                "'python -m pip install -r requirements-vision.txt'."
            ) from exc
        return cv2

    @property
    def is_opened(self) -> bool:
        if self._capture is None:
            return False
        checker = getattr(self._capture, "isOpened", None)
        return bool(checker()) if callable(checker) else True

    def open(self) -> "CameraSource":
        if self.is_opened:
            return self
        try:
            if self._capture_factory is None:
                cv2 = self._opencv()
                if self.backend is None:
                    capture = cv2.VideoCapture(self.camera_index)
                else:
                    capture = cv2.VideoCapture(self.camera_index, self.backend)
            else:
                if self.backend is None:
                    capture = self._capture_factory(self.camera_index)
                else:
                    capture = self._capture_factory(self.camera_index, self.backend)
            self._capture = capture
            if not self.is_opened:
                raise CameraError(f"could not open camera {self.camera_index!r}")

            # OpenCV's stable property IDs avoid importing cv2 for injected fakes.
            setter = getattr(capture, "set", None)
            if callable(setter):
                if self.width is not None:
                    setter(3, float(self.width))  # CAP_PROP_FRAME_WIDTH
                if self.height is not None:
                    setter(4, float(self.height))  # CAP_PROP_FRAME_HEIGHT
                if self.fps is not None:
                    setter(5, float(self.fps))  # CAP_PROP_FPS
            self._origin_s = self._clock()
            self._frame_index = 0
            self.last_error = None
        except Exception as exc:
            self.last_error = exc
            self.close()
            if isinstance(exc, CameraError):
                raise
            raise CameraError(f"failed to initialize camera: {exc}") from exc
        return self

    start = open

    def read(self) -> tuple[bool, Any | None]:
        """Return the conventional OpenCV ``(ok, frame)`` pair."""

        if not self.is_opened:
            self.open()
        assert self._capture is not None
        try:
            ok, frame = self._capture.read()
        except Exception as exc:
            self.last_error = exc
            return False, None
        if not ok or frame is None:
            return False, None
        return True, frame

    def read_frame(self, ts_ms: int | None = None) -> CameraFrame | None:
        ok, image = self.read()
        if not ok:
            return None
        if ts_ms is None:
            if self._origin_s is None:
                self._origin_s = self._clock()
            ts_ms = int((self._clock() - self._origin_s) * 1000)
        result = CameraFrame(image=image, ts_ms=int(ts_ms), frame_index=self._frame_index)
        self._frame_index += 1
        return result

    def get_property(self, property_id: int, default: float | None = None) -> float | None:
        if self._capture is None or not hasattr(self._capture, "get"):
            return default
        try:
            return float(self._capture.get(int(property_id)))
        except Exception:
            return default

    def close(self) -> None:
        capture = self._capture
        self._capture = None
        if capture is not None and hasattr(capture, "release"):
            try:
                capture.release()
            except Exception as exc:
                self.last_error = exc

    release = close

    def __enter__(self) -> "CameraSource":
        return self.open()

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


Camera = CameraSource


__all__ = ["Camera", "CameraError", "CameraFrame", "CameraSource"]
