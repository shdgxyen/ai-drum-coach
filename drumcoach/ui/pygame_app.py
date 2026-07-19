"""Pygame presentation layer for the AI Drum Coach MVP."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
import importlib
import math
import time
from typing import Any

from .widgets import (
    THEME,
    create_font,
    draw_panel,
    draw_progress_bar,
    draw_recent_results,
    draw_text,
    result_color,
    wrap_text,
)


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(name, default)
    return getattr(value, name, default)


def _setting(settings: Any, path: str, default: Any) -> Any:
    current = settings
    for part in path.split("."):
        if isinstance(current, Mapping):
            if part not in current:
                return default
            current = current[part]
        else:
            current = getattr(current, part, None)
            if current is None:
                return default
    return current


class PygameApp:
    """Run the falling-note game around a :class:`GameSession`.

    ``pygame_module`` and ``time_fn`` are injectable to keep the main loop
    deterministic in lightweight/headless tests.  Production callers normally
    leave both unset.
    """

    def __init__(
        self,
        session: Any,
        *,
        chart: Any | None = None,
        input_source: Any | None = None,
        logger: Any | None = None,
        logger_factory: Callable[[], Any] | None = None,
        led_controller: Any | None = None,
        settings: Any | None = None,
        mode: str = "keyboard",
        bpm: float | None = None,
        camera_index: int | None = None,
        pose_model_path: Any | None = None,
        camera_source: Any | None = None,
        pose_tracker: Any | None = None,
        debug: bool = False,
        pygame_module: Any | None = None,
        time_fn: Callable[[], float] = time.perf_counter,
        max_frames: int | None = None,
    ) -> None:
        self.session = session
        self.chart = chart if chart is not None else getattr(session, "chart", None)
        if self.chart is None:
            raise ValueError("PygameApp requires a chart or session.chart")
        self.input_source = input_source
        self.logger = logger
        self.logger_factory = logger_factory
        self.led_controller = led_controller
        self._provided_led_controller = led_controller is not None
        self._led_transport: Any | None = None
        self.combo_rainbow_threshold = 10
        self.settings = settings or {}
        self.mode = str(mode)
        self.bpm = float(bpm if bpm is not None else _field(self.chart, "bpm", 100))
        self.camera_index = camera_index
        self.pose_model_path = pose_model_path
        self.camera_source = camera_source
        self.pose_tracker = pose_tracker
        self.latest_pose_result: dict[str, Any] | None = None
        self._vision_frames = 0
        self._vision_detected_frames = 0
        self._last_vision_poll_ms = float("-inf")
        self._vision_error = ""
        self.debug = bool(debug)
        self._pygame = pygame_module
        self._time_fn = time_fn
        self.max_frames = max_frames

        self.width = int(_setting(self.settings, "app.width", 1000))
        self.height = int(_setting(self.settings, "app.height", 700))
        self.fps = int(_setting(self.settings, "app.fps", 60))
        self.title = str(_setting(self.settings, "app.title", "AI Drum Coach"))
        self.scroll_time_ms = float(
            _setting(self.settings, "game.scroll_time_ms", 2000)
        )
        self.max_hit_window_ms = float(
            _setting(self.settings, "game.max_hit_window_ms", 180)
        )
        self.countdown_ms = min(2000.0, max(750.0, self.scroll_time_ms))

        self.force_level = "normal"
        self.simulated_flip = False
        self.recent_results: deque[Any] = deque(maxlen=5)
        self._all_results: list[Any] = []
        self._judged_note_ids: set[Any] = set()
        self._latest_imu: Any | None = None
        self._summary: dict[str, Any] | None = None
        self._round_finalized = False
        self._round_started = False
        self._running = False
        self._start_time = 0.0
        self._elapsed_ms = -self.countdown_ms
        self._source_error = ""
        self._feedback_error = ""
        self._last_posture_device_ts: int | None = None

        # Serial hits are held briefly so the configured post-hit IMU window is
        # available before posture is judged.  Keyboard and simulator hits stay
        # immediate.
        from drumcoach.analysis.posture import PostureAnalyzer

        gyro_threshold = _setting(
            self.settings, "posture.gyro_flip_threshold_dps", 250.0
        )
        self.posture_analyzer = PostureAnalyzer(
            window_before_ms=int(
                _setting(self.settings, "posture.imu_window_before_ms", 300)
            ),
            window_after_ms=int(
                _setting(self.settings, "posture.imu_window_after_ms", 100)
            ),
            wrist_flip_roll_delta_deg=float(
                _setting(
                    self.settings,
                    "posture.wrist_flip_roll_delta_deg",
                    25.0,
                )
            ),
            wrist_flip_strong_delta_deg=float(
                _setting(
                    self.settings,
                    "posture.wrist_flip_strong_delta_deg",
                    35.0,
                )
            ),
            gyro_flip_threshold_dps=(
                None if gyro_threshold is None else float(gyro_threshold)
            ),
        )
        self._pending_hits: deque[Any] = deque()

    def run(self) -> dict[str, Any]:
        """Open the game window and return the final summary after it closes."""

        pygame = self._load_pygame()
        pygame.init()
        if hasattr(pygame, "font"):
            pygame.font.init()
        try:
            screen = pygame.display.set_mode((self.width, self.height))
            pygame.display.set_caption(self.title)
            clock = pygame.time.Clock()
            fonts = self._make_fonts(pygame)
            self._start_source()
            self._start_vision()
            self._reset_round(
                create_logger=self.logger is None and self.logger_factory is not None
            )
            self._running = True
            frames = 0

            while self._running:
                self._elapsed_ms = (
                    (self._time_fn() - self._start_time) * 1000.0 - self.countdown_ms
                )

                # Capture/infer before KEYDOWN is handled so a hit on the very
                # first playable frame is paired with current wrist keypoints.
                # A restart event below clears ``_round_started``; the guarded
                # update block then skips the stale pre-restart elapsed value.
                if not self._round_finalized and self._elapsed_ms >= 0:
                    self._begin_round()
                    self._poll_vision(self._elapsed_ms)

                for event in pygame.event.get():
                    self._handle_pygame_event(pygame, event)
                    if not self._running:
                        # Ignore any queued gameplay keys after Esc/QUIT in the
                        # same batch; otherwise a final Space can create a
                        # phantom hit while the window is already closing.
                        break

                if self._running and not self._round_finalized:
                    if self._elapsed_ms < 0:
                        self._drain_serial_preroll()
                    elif self._round_started:
                        self._poll_input(self._elapsed_ms)
                        self._update_session(self._elapsed_ms)
                        if self._session_finished(self._elapsed_ms):
                            self._finalize_round("completed")

                self._draw(pygame, screen, fonts)
                pygame.display.flip()
                clock.tick(self.fps)
                frames += 1
                if self.max_frames is not None and frames >= self.max_frames:
                    self._running = False
        finally:
            try:
                self._finalize_round("quit")
            finally:
                self._close_source()
                pygame.quit()

        return dict(self._summary or self._session_summary())

    def _load_pygame(self) -> Any:
        if self._pygame is not None:
            return self._pygame
        try:
            return importlib.import_module("pygame")
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "Pygame is not installed. Run: pip install -r requirements.txt"
            ) from exc

    def _make_fonts(self, pygame: Any) -> dict[str, Any]:
        return {
            "small": create_font(pygame, 16),
            "body": create_font(pygame, 20),
            "title": create_font(pygame, 24, bold=True),
            "score": create_font(pygame, 32, bold=True),
            "feedback": create_font(pygame, 42, bold=True),
            "summary": create_font(pygame, 30, bold=True),
        }

    def _handle_pygame_event(self, pygame: Any, event: Any) -> None:
        if event.type == pygame.QUIT:
            self._running = False
            return
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_ESCAPE:
            self._running = False
        elif event.key == pygame.K_r:
            self._finalize_round("restarted")
            self._reset_round(create_logger=True)
        elif event.key in (pygame.K_1, pygame.K_KP1):
            self._set_force("weak")
        elif event.key in (pygame.K_2, pygame.K_KP2):
            self._set_force("normal")
        elif event.key in (pygame.K_3, pygame.K_KP3):
            self._set_force("strong")
        elif event.key == pygame.K_f:
            self._toggle_flip()
        elif event.key == pygame.K_SPACE and self.mode == "keyboard":
            if not self._round_finalized and self._elapsed_ms >= 0:
                self._process_hit(self._keyboard_hit(self._elapsed_ms))

    def _keyboard_hit(self, now_ms: float) -> Any:
        # Prefer the source's constructor when available, while retaining a
        # simple schema fallback for a source-free keyboard MVP.
        if self.input_source is not None:
            for method_name in ("emit_hit", "create_hit", "make_hit", "hit"):
                method = getattr(self.input_source, method_name, None)
                if callable(method):
                    try:
                        if method_name == "emit_hit":
                            event = method(round(now_ms))
                        else:
                            event = method(
                                now_ms,
                                force_level=self.force_level,
                                flip=self.simulated_flip,
                            )
                    except TypeError:
                        try:
                            event = method(now_ms)
                        except TypeError:
                            continue
                    if event is not None:
                        return event

        from drumcoach.dataio.schema import HitEvent

        peak_by_level = {"weak": 350.0, "normal": 1600.0, "strong": 2850.0}
        return HitEvent(
            ts_ms=round(now_ms),
            source="keyboard",
            peak=peak_by_level[self.force_level],
            force_level=self.force_level,
            raw={"simulated_flip": self.simulated_flip},
        )

    def _set_force(self, force_level: str) -> None:
        self.force_level = force_level
        setter = getattr(self.input_source, "set_force", None)
        if callable(setter):
            setter(force_level)

    def _toggle_flip(self) -> None:
        toggle = getattr(self.input_source, "toggle_flip", None)
        if callable(toggle):
            self.simulated_flip = bool(toggle())
        else:
            self.simulated_flip = not self.simulated_flip

    def _poll_input(self, now_ms: float) -> None:
        if self.input_source is None or self.mode == "keyboard" or now_ms < 0:
            return
        poll = getattr(self.input_source, "poll", None)
        if not callable(poll):
            poll = getattr(self.input_source, "read_events", None)
        if not callable(poll):
            self._source_error = "Input source has no poll() method"
            return
        try:
            try:
                values = poll(now_ms)
            except TypeError:
                values = poll()
        except Exception as exc:  # Hardware must never take down the UI loop.
            self._source_error = f"{type(exc).__name__}: {exc}"
            if self.debug:
                print(f"[input] {self._source_error}")
            return
        source_error = getattr(self.input_source, "last_error", None)
        self._source_error = (
            f"{type(source_error).__name__}: {source_error}" if source_error else ""
        )
        if values is None:
            values = []
        if not isinstance(values, Iterable) or isinstance(values, (str, bytes, Mapping)):
            values = [values]
        values = list(values)
        # Add the complete batch of IMU data first. A serial read can contain a
        # hit followed by its post-hit samples in the same frame.
        for value in values:
            kind = type(value).__name__.lower()
            if "imu" in kind:
                self._latest_imu = value
                self._add_posture_imu(value)
        for value in values:
            kind = type(value).__name__.lower()
            if "imu" in kind:
                continue
            if "hit" in kind or hasattr(value, "peak") or _field(value, "type") == "hit":
                if str(_field(value, "source", "")).lower() == "serial":
                    self._pending_hits.append(value)
                else:
                    self._process_hit(value)
        self._drain_pending_hits(now_ms)

    def _drain_serial_preroll(self) -> None:
        """Retain countdown IMU samples while ignoring countdown hits.

        Rhythm judgement uses the PC-relative timebase, which is reset when the
        round begins.  Posture windows instead use the original ESP uptime from
        each JSON record.  Keeping the final countdown samples therefore gives
        note zero its full pre-hit IMU window without introducing negative game
        timestamps.
        """

        if self.mode != "serial" or self.input_source is None:
            return
        poll = getattr(self.input_source, "poll", None)
        if not callable(poll):
            return
        try:
            values = poll(0) or []
            if not isinstance(values, Iterable) or isinstance(
                values, (str, bytes, Mapping)
            ):
                values = [values]
            for value in values:
                if "imu" in type(value).__name__.lower():
                    self._latest_imu = value
                    self._add_posture_imu(value)
        except Exception as exc:
            self._source_error = f"{type(exc).__name__}: {exc}"

    def _posture_timestamp(self, event: Any) -> int:
        """Return ESP uptime for serial posture, otherwise the event timeline."""

        mapped = int(round(float(_field(event, "ts_ms", 0))))
        if self.mode != "serial":
            return mapped
        raw = _field(event, "raw", {}) or {}
        if not isinstance(raw, Mapping):
            return mapped
        candidate = raw.get("ts_ms")
        if isinstance(candidate, bool):
            return mapped
        try:
            device_ts = float(candidate)
        except (TypeError, ValueError):
            return mapped
        if not math.isfinite(device_ts) or device_ts < 0 or not device_ts.is_integer():
            return mapped
        return int(device_ts)

    def _add_posture_imu(self, event: Any) -> None:
        """Buffer an IMU sample on its device clock for hit-local analysis."""

        timestamp = self._posture_timestamp(event)
        if (
            self.mode == "serial"
            and self._last_posture_device_ts is not None
            and timestamp < self._last_posture_device_ts
        ):
            # A backward device timestamp means the ESP restarted or wrapped;
            # old samples must not be mixed with the new device epoch.
            self.posture_analyzer.clear()
        self._last_posture_device_ts = timestamp
        analyzer_event = event
        if int(round(float(_field(event, "ts_ms", 0)))) != timestamp:
            try:
                analyzer_event = replace(event, ts_ms=timestamp)
            except TypeError:
                # Custom/injected sources may not use dataclasses. They remain
                # usable, but only standard SerialHitSource events are rebased.
                analyzer_event = event
        self.posture_analyzer.add_imu(analyzer_event)

    def _begin_round(self) -> None:
        if self._round_started:
            return
        if self.mode == "serial":
            reset_timebase = getattr(self.input_source, "reset_timebase", None)
            if callable(reset_timebase):
                reset_timebase()
        self._round_started = True

    def _drain_pending_hits(self, now_ms: float, *, force: bool = False) -> None:
        if not self._pending_hits:
            return
        waiting: deque[Any] = deque()
        while self._pending_hits:
            hit = self._pending_hits.popleft()
            ready_ms = (
                float(_field(hit, "ts_ms", 0))
                + self.posture_analyzer.window_after_ms
            )
            if not force and now_ms < ready_ms:
                waiting.append(hit)
                continue
            analysis = self.posture_analyzer.analyze(
                self._posture_timestamp(hit),
            )
            self._process_hit(
                hit,
                posture_grade=analysis.grade,
                log_extra={
                    "posture_roll_delta_deg": analysis.roll_delta_deg,
                    "posture_gyro_peak_dps": analysis.gyro_peak_dps,
                    "posture_sample_count": analysis.sample_count,
                    "posture_severity": analysis.severity,
                },
            )
        self._pending_hits = waiting

    def _process_hit(
        self,
        event: Any,
        *,
        posture_grade: str | None = None,
        log_extra: Mapping[str, Any] | None = None,
    ) -> Any:
        combined_log_extra: dict[str, Any] = {}
        if self.camera_source is not None:
            combined_log_extra.update(self._vision_log_fields())
        combined_log_extra.update(dict(log_extra or {}))
        force_grade = _field(event, "force_level", None)
        raw = _field(event, "raw", {}) or {}
        inferred_posture = "OK"
        if isinstance(raw, Mapping) and (
            raw.get("simulated_flip") or raw.get("flip") or raw.get("is_flip")
        ):
            inferred_posture = "FLIP"
        if posture_grade is None:
            posture_grade = inferred_posture
        if self.mode == "keyboard":
            force_grade = self.force_level
            posture_grade = "FLIP" if self.simulated_flip else "OK"
        previous_results = list(getattr(self.session, "results", ()) or ())
        result = self.session.process_hit(
            event,
            force_grade=force_grade,
            posture_grade=posture_grade,
        )
        current_results = list(getattr(self.session, "results", ()) or ())
        emitted = current_results[len(previous_results) :]
        if emitted:
            for item in emitted:
                self._record_result(
                    item,
                    event if item is result else None,
                    combined_log_extra if item is result else None,
                )
        else:
            self._record_result(result, event, combined_log_extra)
        return result

    def _update_session(self, now_ms: float) -> None:
        # Serial hits are intentionally judged after the post-hit IMU window.
        # Delay note expiry by the same amount so a valid late hit cannot turn
        # into Miss merely because posture analysis was still collecting data.
        update_ms = now_ms
        if self.mode == "serial":
            update_ms = max(0.0, now_ms - self.posture_analyzer.window_after_ms)
        results = self.session.update(update_ms) or []
        if not isinstance(results, Iterable) or isinstance(results, (str, bytes, Mapping)):
            results = [results]
        for result in results:
            self._record_result(result, None)

    def _record_result(
        self,
        result: Any,
        event: Any | None,
        log_extra: Mapping[str, Any] | None = None,
    ) -> None:
        self.recent_results.append(result)
        self._all_results.append(result)
        note_id = _field(result, "note_id", None)
        if note_id is not None:
            self._judged_note_ids.add(note_id)
        self._send_feedback(result)
        if self.logger is not None and not getattr(self.logger, "closed", False):
            self.logger.log_event(result, event, **dict(log_extra or {}))

    def _send_feedback(self, result: Any) -> bool:
        """Send one non-fatal RGB command over the serial input transport."""

        if self.mode != "serial":
            return False
        try:
            from drumcoach.feedback.colors import color_for_grade
            from drumcoach.feedback.led import LedCommand

            combo = int(_field(result, "combo", 0) or 0)
            final_grade = str(_field(result, "final_grade", "UNKNOWN"))
            color = color_for_grade(
                final_grade,
                combo=combo,
                rainbow_threshold=self.combo_rainbow_threshold,
            )
            # Respect a configured/result color unless this is a successful
            # combo-rainbow command.
            if color != "rainbow":
                color = str(_field(result, "color", color)).lower()
            effect = "rainbow" if color == "rainbow" else (
                "pulse" if color == "purple" else "flash"
            )
            duration_ms = 500 if effect == "rainbow" else (300 if effect == "pulse" else 120)
            command = LedCommand(
                color=color,
                effect=effect,
                duration_ms=duration_ms,
                reason="combo" if effect == "rainbow" else final_grade.lower(),
            )

            write_json = getattr(self.input_source, "write_json", None)
            if callable(write_json):
                accepted = write_json(command.as_dict())
                success = accepted is not False
            else:
                controller = self._shared_led_controller()
                success = bool(controller and controller.send(command))
            self._feedback_error = "" if success else "LED feedback write failed"
            return success
        except Exception as exc:
            self._feedback_error = f"LED {type(exc).__name__}: {exc}"
            if self.debug:
                print(f"[feedback] {self._feedback_error}")
            return False

    def _shared_led_controller(self) -> Any | None:
        if self._provided_led_controller:
            return self.led_controller
        transport = getattr(self.input_source, "serial", None)
        if transport is None:
            return None
        if self.led_controller is None or transport is not self._led_transport:
            from drumcoach.feedback.serial_led import SerialLEDController

            self.led_controller = SerialLEDController(
                serial_instance=transport,
                close_shared=False,
                raise_on_error=False,
            )
            self._led_transport = transport
        return self.led_controller

    def _session_finished(self, now_ms: float) -> bool:
        value = getattr(self.session, "finished", None)
        if callable(value):
            try:
                return bool(value(now_ms))
            except TypeError:
                return bool(value())
        if value is not None:
            return bool(value)
        notes = list(_field(self.chart, "notes", []) or [])
        if not notes:
            return now_ms >= 0
        end_ms = max(float(_field(note, "time_ms", 0)) for note in notes)
        return now_ms > end_ms + self.max_hit_window_ms + 250

    def _start_source(self) -> None:
        start = getattr(self.input_source, "start", None)
        if callable(start):
            start()

    def _start_vision(self) -> None:
        """Open the optional camera and current MediaPipe Tasks tracker."""

        if self.camera_index is None and self.camera_source is None:
            return
        try:
            if self.camera_source is None:
                from drumcoach.vision.camera import CameraSource

                self.camera_source = CameraSource(
                    self.camera_index if self.camera_index is not None else 0,
                    width=640,
                    height=480,
                    fps=30,
                )
            if self.pose_tracker is None:
                from drumcoach.vision.pose_tracker import PoseTracker

                self.pose_tracker = PoseTracker(model_path=self.pose_model_path)
            opener = getattr(self.camera_source, "open", None)
            if not callable(opener):
                opener = getattr(self.camera_source, "start", None)
            if callable(opener):
                opener()
            starter = getattr(self.pose_tracker, "start", None)
            if callable(starter):
                starter()
            self._vision_error = ""
        except Exception as exc:
            self._close_vision()
            raise RuntimeError(
                "camera keypoint startup failed: "
                f"{exc}. Install requirements-vision.txt and download the pose model."
            ) from exc

    def _poll_vision(self, now_ms: float) -> None:
        if self.camera_source is None or self.pose_tracker is None:
            return
        # Pose inference at about 30 Hz is sufficient and keeps the 60 FPS game
        # loop responsive on ordinary student laptops.
        if now_ms - self._last_vision_poll_ms < 33.0:
            return
        self._last_vision_poll_ms = now_ms
        try:
            reader = getattr(self.camera_source, "read_frame", None)
            if not callable(reader):
                raise TypeError("camera source has no read_frame() method")
            try:
                frame = reader(ts_ms=max(0, int(now_ms)))
            except TypeError:
                frame = reader()
            if frame is None:
                self._vision_error = "Camera did not return a frame"
                return
            processor = getattr(self.pose_tracker, "process_frame", None)
            if not callable(processor):
                raise TypeError("pose tracker has no process_frame() method")
            try:
                result = processor(frame, timestamp_ms=max(0, int(now_ms)))
            except TypeError:
                result = processor(frame)
            self.latest_pose_result = dict(result or {})
            self._vision_frames += 1
            if self.latest_pose_result.get("pose_detected"):
                self._vision_detected_frames += 1
            self._vision_error = ""
        except Exception as exc:
            self._vision_error = f"Camera {type(exc).__name__}: {exc}"
            if self.debug:
                print(f"[vision] {self._vision_error}")

    def _vision_log_fields(self) -> dict[str, Any]:
        result = self.latest_pose_result or {}
        fields: dict[str, Any] = {
            "vision_pose_detected": bool(result.get("pose_detected", False)),
            "vision_ts_ms": result.get("timestamp_ms"),
        }
        wrists = result.get("wrists", {}) or {}
        for side in ("left", "right"):
            wrist = wrists.get(side)
            if not isinstance(wrist, Mapping):
                continue
            for key in ("x", "y", "z", "pixel_x", "pixel_y", "visibility"):
                if key in wrist:
                    fields[f"vision_{side}_wrist_{key}"] = wrist[key]
        return fields

    def _close_vision(self) -> None:
        for resource in (self.pose_tracker, self.camera_source):
            closer = getattr(resource, "close", None)
            if not callable(closer):
                closer = getattr(resource, "release", None)
            if callable(closer):
                try:
                    closer()
                except Exception as exc:
                    self._vision_error = f"Camera close {type(exc).__name__}: {exc}"

    def _close_source(self) -> None:
        self._close_vision()
        close_led = getattr(self.led_controller, "close", None)
        if callable(close_led):
            close_led()
        close = getattr(self.input_source, "close", None)
        if callable(close):
            close()

    def _reset_round(self, *, create_logger: bool) -> None:
        reset = getattr(self.session, "reset", None)
        if callable(reset):
            reset()
        source_reset = getattr(self.input_source, "reset", None)
        if callable(source_reset):
            source_reset()
        self.posture_analyzer.clear()
        self._last_posture_device_ts = None
        self._pending_hits.clear()
        self.force_level = "normal"
        self.simulated_flip = False
        self.recent_results.clear()
        self._all_results.clear()
        self._judged_note_ids.clear()
        self._summary = None
        self._round_finalized = False
        self._round_started = False
        self._source_error = ""
        self._feedback_error = ""
        self._vision_error = ""
        self.latest_pose_result = None
        self._vision_frames = 0
        self._vision_detected_frames = 0
        self._last_vision_poll_ms = float("-inf")
        self._start_time = self._time_fn()
        self._elapsed_ms = -self.countdown_ms
        if create_logger and self.logger_factory is not None:
            self.logger = self.logger_factory()

    def _session_summary(self) -> dict[str, Any]:
        summary = self.session.summary()
        if isinstance(summary, Mapping):
            payload = dict(summary)
            if self.camera_source is not None:
                payload["vision_frames"] = self._vision_frames
                payload["vision_detected_frames"] = self._vision_detected_frames
            return payload
        if hasattr(summary, "__dict__"):
            return {
                key: value
                for key, value in vars(summary).items()
                if not key.startswith("_")
            }
        return {"summary": summary}

    def _finalize_round(self, reason: str) -> None:
        if self._round_finalized:
            return
        # Preserve a serial hit even when the user exits during its short
        # post-hit collection window; available samples still yield a useful
        # FLIP/OK/UNKNOWN grade.
        self._drain_pending_hits(self._elapsed_ms, force=True)
        self._summary = self._session_summary()
        self._summary.setdefault("completed", reason == "completed")
        self._summary.setdefault("ended_reason", reason)
        if self.logger is not None and not getattr(self.logger, "closed", False):
            self.logger.write_summary(self._summary)
            self.logger.close()
        self._round_finalized = True

    def _score_combo(self) -> tuple[int, int, int]:
        holders = (
            getattr(self.session, "score_state", None),
            getattr(self.session, "scoring", None),
            self.session,
        )
        score = combo = max_combo = 0
        for holder in holders:
            if holder is None:
                continue
            score_value = _field(holder, "score", _field(holder, "total_score", None))
            combo_value = _field(holder, "combo", None)
            max_value = _field(holder, "max_combo", None)
            if score_value is not None:
                score = int(score_value)
            if combo_value is not None:
                combo = int(combo_value)
            if max_value is not None:
                max_combo = int(max_value)
        if self._summary:
            score = int(self._summary.get("score", score))
            max_combo = int(self._summary.get("max_combo", max_combo))
        return score, combo, max_combo

    def _draw(self, pygame: Any, screen: Any, fonts: dict[str, Any]) -> None:
        screen.fill(THEME.background)
        score, combo, _ = self._score_combo()
        margin = 20
        header = pygame.Rect(margin, margin, self.width - margin * 2, 82)
        draw_panel(pygame, screen, header)
        draw_text(screen, self.title, fonts["title"], THEME.text, (38, 34))
        draw_text(
            screen,
            f"SCORE  {score:,}",
            fonts["score"],
            THEME.cyan,
            (self.width * 0.43, 60),
            anchor="center",
        )
        draw_text(
            screen,
            f"COMBO  x{combo}",
            fonts["title"],
            THEME.green if combo else THEME.muted,
            (self.width * 0.67, 60),
            anchor="center",
        )
        draw_text(
            screen,
            f"{self.bpm:g} BPM  |  {self.mode.upper()}",
            fonts["small"],
            THEME.muted,
            (self.width - 38, 48),
            anchor="topright",
        )

        content_top = 118
        footer_height = 70
        content_bottom = self.height - footer_height
        side_width = max(270, round(self.width * 0.29))
        lane_rect = pygame.Rect(
            margin,
            content_top,
            self.width - margin * 3 - side_width,
            content_bottom - content_top,
        )
        side_rect = pygame.Rect(
            lane_rect.right + margin,
            content_top,
            side_width,
            lane_rect.height,
        )
        self._draw_lane(pygame, screen, lane_rect, fonts)
        draw_recent_results(
            pygame,
            screen,
            side_rect,
            self.recent_results,
            title_font=fonts["body"],
            body_font=fonts["small"],
            limit=5,
        )
        self._draw_footer(pygame, screen, fonts)
        if self._round_finalized:
            self._draw_summary(pygame, screen, fonts)

    def _draw_lane(
        self,
        pygame: Any,
        screen: Any,
        rect: Any,
        fonts: dict[str, Any],
    ) -> None:
        draw_panel(pygame, screen, rect, fill=(17, 24, 39))
        center_x = rect.centerx
        judgement_y = rect.bottom - 74
        pygame.draw.line(
            screen,
            THEME.cyan,
            (rect.x + 28, judgement_y),
            (rect.right - 28, judgement_y),
            width=4,
        )
        pygame.draw.circle(screen, THEME.cyan, (center_x, judgement_y), 37, width=3)
        travel = max(1, judgement_y - (rect.y + 30))
        notes = list(_field(self.chart, "notes", []) or [])
        for index, note in enumerate(notes):
            note_time = float(_field(note, "time_ms", 0))
            delta = note_time - self._elapsed_ms
            if delta > self.scroll_time_ms or delta < -self.max_hit_window_ms:
                continue
            note_id = _field(note, "note_id", _field(note, "id", index))
            if note_id in self._judged_note_ids:
                continue
            y = judgement_y - (delta / self.scroll_time_ms) * travel
            accent = bool(_field(note, "accent", False))
            radius = 24 if accent else 19
            color = THEME.yellow if accent else THEME.cyan
            pygame.draw.circle(screen, (7, 12, 23), (center_x, round(y)), radius + 5)
            pygame.draw.circle(screen, color, (center_x, round(y)), radius)
            pygame.draw.circle(
                screen, THEME.text, (center_x, round(y)), radius, width=2
            )

        if self._elapsed_ms < 0:
            count = max(1, int((-self._elapsed_ms + 999) // 1000))
            draw_text(
                screen,
                str(count),
                fonts["feedback"],
                THEME.yellow,
                (center_x, rect.centery),
                anchor="center",
            )
        elif self.recent_results:
            latest = self.recent_results[-1]
            grade = _field(latest, "final_grade", _field(latest, "rhythm_grade", ""))
            color = result_color(_field(latest, "color", grade))
            draw_text(
                screen,
                grade,
                fonts["feedback"],
                color,
                (center_x, rect.y + 55),
                anchor="center",
            )
            message = _field(latest, "message", "")
            if message and str(message).upper() != str(grade).upper():
                draw_text(
                    screen,
                    message,
                    fonts["small"],
                    THEME.text,
                    (center_x, rect.y + 93),
                    anchor="center",
                )

        total_ms = max(
            [float(_field(note, "time_ms", 0)) for note in notes] + [1.0]
        ) + self.max_hit_window_ms
        progress = max(0.0, self._elapsed_ms) / total_ms
        bar_rect = pygame.Rect(rect.x + 28, rect.bottom - 28, rect.width - 56, 8)
        draw_progress_bar(pygame, screen, bar_rect, progress)

    def _draw_footer(self, pygame: Any, screen: Any, fonts: dict[str, Any]) -> None:
        y = self.height - 58
        force_label = self.force_level.upper()
        posture_label = "FLIP" if self.simulated_flip else "OK"
        if self.mode != "keyboard":
            if self.recent_results:
                force_label = str(
                    _field(self.recent_results[-1], "force_grade", "UNKNOWN")
                ).upper()
                posture_label = str(
                    _field(self.recent_results[-1], "posture_grade", "UNKNOWN")
                ).upper()
            else:
                force_label = "WAITING"
                posture_label = "WAITING"
            if self._pending_hits:
                posture_label = "ANALYZING"
        force_color = result_color(force_label)
        posture_color = result_color(posture_label)
        if posture_label == "OK":
            posture_color = THEME.green
        draw_text(
            screen,
            f"力度: {force_label}",
            fonts["body"],
            force_color,
            (24, y),
        )
        draw_text(
            screen,
            f"姿势: {posture_label}",
            fonts["body"],
            posture_color,
            (190, y),
        )
        if self.camera_source is not None:
            camera_ok = bool(
                self.latest_pose_result
                and self.latest_pose_result.get("pose_detected")
            )
            camera_label = "POSE" if camera_ok else "NO POSE"
            draw_text(
                screen,
                f"CAM: {camera_label}",
                fonts["small"],
                THEME.green if camera_ok else THEME.yellow,
                (355, y + 4),
            )
        help_text = "Space 击打   1/2/3 力度   F 翻腕   R 重开   Esc 退出"
        if self.mode != "keyboard":
            help_text = "R 重开   Esc 退出"
        draw_text(
            screen,
            help_text,
            fonts["small"],
            THEME.muted,
            (self.width - 24, y + 4),
            anchor="topright",
        )
        status_error = self._source_error or self._feedback_error or self._vision_error
        if status_error:
            draw_text(
                screen,
                status_error[:70],
                fonts["small"],
                THEME.red,
                (self.width - 24, self.height - 22),
                anchor="bottomright",
            )

    def _draw_summary(
        self,
        pygame: Any,
        screen: Any,
        fonts: dict[str, Any],
    ) -> None:
        veil = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        veil.fill((3, 7, 15, 205))
        screen.blit(veil, (0, 0))
        width = min(650, self.width - 80)
        height = min(500, self.height - 80)
        panel = pygame.Rect(0, 0, width, height)
        panel.center = (self.width // 2, self.height // 2)
        draw_panel(pygame, screen, panel, fill=THEME.panel, border=THEME.cyan)
        summary = self._summary or {}
        draw_text(
            screen,
            "训练完成",
            fonts["summary"],
            THEME.text,
            (panel.centerx, panel.y + 30),
            anchor="midtop",
        )
        score = summary.get("score", 0)
        max_combo = summary.get("max_combo", 0)
        draw_text(
            screen,
            f"本轮得分  {score}",
            fonts["feedback"],
            THEME.cyan,
            (panel.centerx, panel.y + 82),
            anchor="midtop",
        )
        draw_text(
            screen,
            f"最高 Combo  {max_combo}",
            fonts["body"],
            THEME.green,
            (panel.centerx, panel.y + 137),
            anchor="midtop",
        )

        counts = summary.get("counts", {}) or {}
        grades = ("PERFECT", "GOOD", "OK", "MISS", "FLIP", "WEAK", "STRONG")
        visible = [f"{grade} {counts.get(grade, 0)}" for grade in grades]
        for index, label in enumerate(visible):
            column = index % 4
            row = index // 4
            x = panel.x + 70 + column * ((panel.width - 120) // 4)
            y = panel.y + 190 + row * 38
            grade = label.split()[0]
            draw_text(screen, label, fonts["small"], result_color(grade), (x, y))

        avg = summary.get("avg_abs_dt_ms", None)
        if avg is not None:
            draw_text(
                screen,
                f"平均节奏误差  {float(avg):.1f} ms",
                fonts["body"],
                THEME.text,
                (panel.x + 44, panel.y + 280),
            )
        suggestions = summary.get("suggestions", []) or []
        y = panel.y + 322
        for suggestion in list(suggestions)[:3]:
            for line in wrap_text(f"• {suggestion}", fonts["small"], panel.width - 88):
                draw_text(screen, line, fonts["small"], THEME.muted, (panel.x + 44, y))
                y += 23
        draw_text(
            screen,
            "R 再来一次    Esc 退出",
            fonts["body"],
            THEME.yellow,
            (panel.centerx, panel.bottom - 42),
            anchor="center",
        )


def run_pygame(session: Any, **kwargs: Any) -> dict[str, Any]:
    """Convenience wrapper used by small integrations and examples."""

    return PygameApp(session, **kwargs).run()


__all__ = ["PygameApp", "run_pygame"]
