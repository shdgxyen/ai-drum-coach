from __future__ import annotations

from collections import deque
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from drumcoach.app import build_parser, create_runtime, validate_args
from drumcoach.config import AppConfig, GameConfig, PostureConfig, Settings
from drumcoach.dataio.logger import SessionLogger
from drumcoach.game.chart import Chart, Note, generate_chart
from drumcoach.game.session import GameSession
from drumcoach.sensors.keyboard_source import KeyboardHitSource
from drumcoach.sensors.serial_source import SerialHitSource
from drumcoach.sensors.simulator import SimulatorHitSource
from drumcoach.ui.pygame_app import PygameApp


class SequenceClock:
    """Return deterministic seconds, then retain the final value."""

    def __init__(self, *values: float) -> None:
        self._values = deque(values)
        self._last = values[-1] if values else 0.0

    def __call__(self) -> float:
        if self._values:
            self._last = self._values.popleft()
        return self._last


class FakeSerial:
    def __init__(self) -> None:
        self.lines: deque[bytes] = deque()
        self.writes: list[bytes] = []
        self.is_open = True

    @property
    def in_waiting(self) -> int:
        return len(self.lines)

    def readline(self) -> bytes:
        return self.lines.popleft() if self.lines else b""

    def write(self, payload: bytes) -> int:
        self.writes.append(payload)
        return len(payload)

    def open(self) -> None:
        self.is_open = True

    def close(self) -> None:
        self.is_open = False


class FakeCamera:
    def __init__(self) -> None:
        self.opened = False
        self.closed = False
        self.timestamps: list[int] = []

    def open(self) -> "FakeCamera":
        self.opened = True
        return self

    def read_frame(self, ts_ms: int) -> SimpleNamespace:
        self.timestamps.append(ts_ms)
        return SimpleNamespace(image=object(), ts_ms=ts_ms, frame_index=0)

    def close(self) -> None:
        self.closed = True


class FakePoseTracker:
    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.timestamps: list[int] = []

    def start(self) -> "FakePoseTracker":
        self.started = True
        return self

    def process_frame(
        self,
        frame: object,
        timestamp_ms: int,
    ) -> dict[str, Any]:
        assert getattr(frame, "ts_ms") == timestamp_ms
        self.timestamps.append(timestamp_ms)
        return {
            "pose_detected": True,
            "timestamp_ms": timestamp_ms,
            "wrists": {
                "left": {
                    "x": 0.25,
                    "y": 0.5,
                    "z": -0.1,
                    "pixel_x": 160,
                    "pixel_y": 240,
                    "visibility": 0.95,
                },
                "right": {
                    "x": 0.75,
                    "y": 0.5,
                    "z": -0.1,
                    "pixel_x": 480,
                    "pixel_y": 240,
                    "visibility": 0.96,
                },
            },
        }

    def close(self) -> None:
        self.closed = True


def _headless_pygame(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    monkeypatch.setenv("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    return pytest.importorskip("pygame")


def _small_settings(*, note_count: int) -> Settings:
    return Settings(
        app=AppConfig(width=640, height=480, fps=1000),
        game=GameConfig(note_count=note_count, scroll_time_ms=750),
    )


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_keyboard_first_note_survives_countdown_then_reset_and_quit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Space on the first playable frame must hit note zero, not be swallowed."""

    pygame = _headless_pygame(monkeypatch)
    chart = Chart(
        "first-note",
        100,
        (Note(time_ms=0, note_id=0), Note(time_ms=600, note_id=1)),
    )
    settings = _small_settings(note_count=2)
    source = KeyboardHitSource()
    loggers: list[SessionLogger] = []

    def logger_factory() -> SessionLogger:
        logger = SessionLogger(tmp_path, session_id=f"round-{len(loggers) + 1}")
        loggers.append(logger)
        return logger

    event_batches = iter(
        [
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)],
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r)],
            [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE)],
        ]
    )
    monkeypatch.setattr(pygame.event, "get", lambda: next(event_batches, []))

    app = PygameApp(
        GameSession(chart, settings),
        chart=chart,
        input_source=source,
        logger_factory=logger_factory,
        settings=settings,
        mode="keyboard",
        pygame_module=pygame,
        # reset origin, first frame at countdown end, frame two, reset origin,
        # and the final Esc frame while the restarted round is counting down.
        time_fn=SequenceClock(0.0, 0.75, 0.76, 0.76, 0.77),
        max_frames=5,
    )

    final_summary = app.run()

    assert len(loggers) == 2
    first = _read_json(loggers[0].summary_path)
    restarted = _read_json(loggers[1].summary_path)
    first_events = [
        json.loads(line)
        for line in loggers[0].events_path.read_text(encoding="utf-8").splitlines()
    ]

    assert first["ended_reason"] == "restarted"
    assert first["finished"] is False
    assert first["event_count"] == 1
    assert first_events[0]["note_id"] == 0
    assert first_events[0]["hit_ts_ms"] == 0
    assert first_events[0]["rhythm_grade"] == "PERFECT"
    assert restarted["ended_reason"] == "quit"
    assert restarted["event_count"] == 0
    assert final_summary["ended_reason"] == "quit"
    assert source.running is False


def test_simulator_completes_headless_round_and_persists_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pygame = _headless_pygame(monkeypatch)
    chart = generate_chart(bpm=600, note_count=2)
    settings = _small_settings(note_count=2)
    logger = SessionLogger(tmp_path, session_id="simulator")
    monkeypatch.setattr(pygame.event, "get", lambda: [])
    app = PygameApp(
        GameSession(chart, settings),
        chart=chart,
        input_source=SimulatorHitSource(bpm=600, note_count=2),
        logger=logger,
        settings=settings,
        mode="simulator",
        pygame_module=pygame,
        time_fn=SequenceClock(0.0, 0.75, 0.85),
        max_frames=2,
    )

    summary = app.run()
    persisted = _read_json(logger.summary_path)

    assert summary["finished"] is True
    assert summary["counts"]["PERFECT"] == 2
    assert summary["score"] == 203
    assert persisted["ended_reason"] == "completed"
    assert persisted["event_count"] == 2


def test_camera_keypoints_are_current_on_first_note_and_logged(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first hit after countdown must not be logged before camera inference."""

    pygame = _headless_pygame(monkeypatch)
    chart = Chart("vision-first-note", 100, (Note(time_ms=0, note_id=0),))
    settings = _small_settings(note_count=1)
    logger = SessionLogger(tmp_path, session_id="vision")
    camera = FakeCamera()
    tracker = FakePoseTracker()
    batches = iter([[pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE)]])
    monkeypatch.setattr(pygame.event, "get", lambda: next(batches, []))
    app = PygameApp(
        GameSession(chart, settings),
        chart=chart,
        input_source=KeyboardHitSource(),
        logger=logger,
        settings=settings,
        mode="keyboard",
        camera_source=camera,
        pose_tracker=tracker,
        pygame_module=pygame,
        time_fn=SequenceClock(0.0, 0.75),
        max_frames=1,
    )

    app.run()

    event = json.loads(logger.events_path.read_text(encoding="utf-8"))
    summary = _read_json(logger.summary_path)
    assert camera.opened and camera.closed
    assert tracker.started and tracker.closed
    assert camera.timestamps == tracker.timestamps == [0]
    assert event["vision_pose_detected"] is True
    assert event["vision_ts_ms"] == 0
    assert event["vision_left_wrist_pixel_x"] == 160
    assert event["vision_right_wrist_visibility"] == pytest.approx(0.96)
    assert summary["vision_frames"] == 1
    assert summary["vision_detected_frames"] == 1


def test_escape_stops_remaining_frame_without_a_phantom_hit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once Esc requests quit, later queued input from that frame is ignored."""

    pygame = _headless_pygame(monkeypatch)
    chart = Chart("escape", 100, (Note(time_ms=0, note_id=0),))
    settings = _small_settings(note_count=1)
    logger = SessionLogger(tmp_path, session_id="escape")
    batches = iter(
        [
            [
                pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE),
                pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE),
            ]
        ]
    )
    monkeypatch.setattr(pygame.event, "get", lambda: next(batches, []))
    app = PygameApp(
        GameSession(chart, settings),
        chart=chart,
        input_source=KeyboardHitSource(),
        logger=logger,
        settings=settings,
        mode="keyboard",
        pygame_module=pygame,
        time_fn=SequenceClock(0.0, 0.75),
        max_frames=1,
    )

    summary = app.run()
    persisted = _read_json(logger.summary_path)

    assert summary["ended_reason"] == "quit"
    assert summary["score"] == 0
    assert persisted["event_count"] == 0
    assert logger.events_path.read_text(encoding="utf-8") == ""


def test_runtime_simulator_follows_loaded_chart_times_and_lanes(tmp_path: Path) -> None:
    """A simulator demo must replay the loaded chart, not a new quarter-note chart."""

    chart_path = tmp_path / "irregular_chart.yaml"
    chart_path.write_text(
        """\
name: irregular
bpm: 60
notes:
  - time_ms: 0
    lane: center
  - time_ms: 250
    lane: rim
""",
        encoding="utf-8",
    )
    parser = build_parser()
    args = parser.parse_args(
        [
            "--mode",
            "simulator",
            "--chart",
            str(chart_path),
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )
    validate_args(parser, args)
    runtime = create_runtime(args)
    runtime.input_source.start()

    events = runtime.input_source.poll(250)

    assert [(event.ts_ms, event.pad) for event in events] == [
        (0, "center"),
        (250, "rim"),
    ]


def test_serial_hit_uses_mapped_time_post_hit_imu_shared_rgb_and_logger(
    tmp_path: Path,
) -> None:
    """Exercise the sensor-to-report path without opening real hardware."""

    chart = Chart("serial", 100, (Note(time_ms=100, note_id=0),))
    settings = Settings(
        game=GameConfig(note_count=1),
        posture=PostureConfig(
            imu_window_before_ms=300,
            imu_window_after_ms=100,
            wrist_flip_roll_delta_deg=25,
            wrist_flip_strong_delta_deg=35,
            gyro_flip_threshold_dps=250,
        ),
    )
    transport = FakeSerial()
    source = SerialHitSource("COM_TEST", serial_instance=transport).start()
    logger = SessionLogger(tmp_path, session_id="serial")
    session = GameSession(chart, settings)
    app = PygameApp(
        session,
        chart=chart,
        input_source=source,
        logger=logger,
        settings=settings,
        mode="serial",
    )

    # Establish the ESP-uptime -> game-time mapping with a pre-hit sample.
    transport.lines.append(
        b'{"type":"imu","ts_ms":900,"roll":0,"gx":10,"gz":20}\n'
    )
    app._poll_input(0)

    transport.lines.append(
        b'{"type":"hit","ts_ms":1000,"pad":"center","peak":1600}\n'
    )
    app._poll_input(100)
    assert session.results == ()

    # The post-hit sample is available at mapped t=200, but judgement remains
    # deferred until the complete configured 100 ms window has elapsed.
    transport.lines.append(
        b'{"type":"imu","ts_ms":1100,"roll":40,"gx":20,"gz":40}\n'
    )
    app._poll_input(199)
    assert session.results == ()

    app._poll_input(200)
    result = session.results[0]
    app._elapsed_ms = 200
    app._finalize_round("completed")

    records = [
        json.loads(line)
        for line in logger.events_path.read_text(encoding="utf-8").splitlines()
    ]
    led_payload = json.loads(transport.writes[0].decode("utf-8"))
    summary = _read_json(logger.summary_path)

    assert result.hit_ts_ms == 100
    assert result.posture_grade == "FLIP"
    assert result.final_grade == "FLIP"
    assert records[0]["raw"]["ts_ms"] == 1000
    assert records[0]["posture_roll_delta_deg"] == pytest.approx(40)
    assert records[0]["posture_sample_count"] == 2
    assert records[0]["posture_severity"] == "STRONG"
    assert led_payload == {
        "cmd": "led",
        "color": "purple",
        "effect": "pulse",
        "duration_ms": 300,
        "reason": "flip",
    }
    assert source.serial is transport
    assert summary["event_count"] == 1
    assert summary["counts"]["FLIP"] == 1


def test_first_serial_note_keeps_countdown_imu_preroll() -> None:
    """Note zero receives the full pre/post IMU window across timebase reset."""

    chart = Chart("serial-first", 100, (Note(time_ms=0, note_id=0),))
    settings = Settings(
        game=GameConfig(note_count=1),
        posture=PostureConfig(
            imu_window_before_ms=300,
            imu_window_after_ms=100,
            wrist_flip_roll_delta_deg=25,
            wrist_flip_strong_delta_deg=35,
            gyro_flip_threshold_dps=250,
        ),
    )
    transport = FakeSerial()
    source = SerialHitSource("COM_TEST", serial_instance=transport).start()
    session = GameSession(chart, settings)
    app = PygameApp(
        session,
        chart=chart,
        input_source=source,
        settings=settings,
        mode="serial",
    )

    # These samples arrive during the visual countdown and stay on ESP uptime.
    transport.lines.append(
        b'{"type":"imu","ts_ms":700,"roll":0,"gx":10,"gz":20}\n'
    )
    app._drain_serial_preroll()
    transport.lines.append(
        b'{"type":"imu","ts_ms":900,"roll":5,"gx":10,"gz":20}\n'
    )
    app._drain_serial_preroll()
    assert [event.ts_ms for event in app.posture_analyzer.events] == [700, 900]

    # Gameplay starts at PC time zero, but IMU posture continues comparing the
    # hit and samples on their common, unmodified ESP device clock.
    app._begin_round()
    transport.lines.append(
        b'{"type":"hit","ts_ms":1000,"pad":"center","peak":1600}\n'
    )
    app._poll_input(0)
    transport.lines.append(
        b'{"type":"imu","ts_ms":1100,"roll":40,"gx":20,"gz":40}\n'
    )
    app._poll_input(100)

    result = session.results[0]
    assert result.hit_ts_ms == 0
    assert result.posture_grade == "FLIP"
    assert result.final_grade == "FLIP"
    assert len(app.posture_analyzer.events) == 3
