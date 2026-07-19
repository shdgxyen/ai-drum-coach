"""Command-line composition root for AI Drum Coach."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import sys
from typing import Any, Sequence


MODES = ("keyboard", "simulator", "serial")
DEFAULT_POSE_MODEL = Path("models/pose_landmarker_lite.task")


def _positive_number(value: str) -> float:
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number") from exc
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a finite number greater than zero")
    return number


def _non_negative_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="drumcoach",
        description=(
            "AI Drum Coach - falling-note rhythm, force, and wrist-posture trainer"
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--mode",
        choices=MODES,
        default="keyboard",
        help="hit input source",
    )
    parser.add_argument(
        "--bpm",
        type=_positive_number,
        default=None,
        help="BPM for an automatically generated 32-note chart",
    )
    parser.add_argument(
        "--chart",
        type=Path,
        default=None,
        metavar="YAML",
        help="load a YAML chart instead of generating one",
    )
    parser.add_argument(
        "--port",
        default=None,
        metavar="PORT",
        help="ESP32 serial port (required in serial mode)",
    )
    parser.add_argument(
        "--camera",
        type=_non_negative_int,
        default=None,
        metavar="INDEX",
        help="enable MediaPipe pose keypoints from this camera index",
    )
    parser.add_argument(
        "--pose-model",
        type=Path,
        default=DEFAULT_POSE_MODEL,
        metavar="TASK",
        help="MediaPipe Pose Landmarker .task model used with --camera",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=Path("data/logs"),
        metavar="DIR",
        help="directory for JSONL events and JSON summaries",
    )
    parser.add_argument(
        "--settings",
        type=Path,
        default=None,
        metavar="YAML",
        help="override config/settings.yaml",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="show runtime details and full errors",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 0.1.0",
    )
    return parser


def validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Validate combinations that argparse types alone cannot express."""

    if args.mode == "serial" and not args.port:
        parser.error("--port is required when --mode serial is selected")
    if args.mode != "serial" and args.port:
        parser.error("--port can only be used with --mode serial")
    if args.chart is not None and args.bpm is not None:
        parser.error("--bpm and --chart cannot be used together; chart timing wins")
    if args.chart is not None and not args.chart.is_file():
        parser.error(f"chart file does not exist: {args.chart}")
    if args.settings is not None and not args.settings.is_file():
        parser.error(f"settings file does not exist: {args.settings}")
    if args.camera is not None and not args.pose_model.is_file():
        parser.error(
            f"pose model does not exist: {args.pose_model}; "
            "run 'python scripts/download_models.py' first"
        )
    if args.log_dir.exists() and not args.log_dir.is_dir():
        parser.error(f"log path is not a directory: {args.log_dir}")


@dataclass
class Runtime:
    app: Any
    chart: Any
    settings: Any
    input_source: Any


def create_runtime(args: argparse.Namespace) -> Runtime:
    """Construct a fully wired runtime without opening a display."""

    from drumcoach.config import load_settings
    from drumcoach.dataio.logger import SessionLogger
    from drumcoach.game.chart import generate_chart, load_chart
    from drumcoach.game.session import GameSession
    from drumcoach.sensors.keyboard_source import KeyboardHitSource
    from drumcoach.sensors.serial_source import SerialHitSource
    from drumcoach.sensors.simulator import SimulatorHitSource
    from drumcoach.ui.pygame_app import PygameApp

    settings = load_settings(args.settings)
    if args.chart is not None:
        chart = load_chart(args.chart)
    else:
        bpm = args.bpm if args.bpm is not None else settings.game.bpm
        chart = generate_chart(bpm=bpm, note_count=settings.game.note_count)

    if args.mode == "keyboard":
        input_source = KeyboardHitSource()
    elif args.mode == "simulator":
        input_source = SimulatorHitSource(
            bpm=chart.bpm,
            note_schedule=chart.notes,
        )
    else:
        input_source = SerialHitSource(
            port=args.port,
            baudrate=settings.serial.baudrate,
            timeout_s=settings.serial.timeout_s,
            raise_on_error=False,
        )

    session = GameSession(chart, settings)
    metadata = {
        "mode": args.mode,
        "chart": chart.name,
        "bpm": chart.bpm,
    }
    if args.port:
        metadata["port"] = args.port
    if args.camera is not None:
        metadata["camera"] = args.camera
        metadata["pose_model"] = str(args.pose_model)

    def logger_factory() -> SessionLogger:
        return SessionLogger(args.log_dir, metadata=metadata)

    game_app = PygameApp(
        session,
        chart=chart,
        input_source=input_source,
        logger_factory=logger_factory,
        settings=settings,
        mode=args.mode,
        bpm=chart.bpm,
        camera_index=args.camera,
        pose_model_path=args.pose_model if args.camera is not None else None,
        debug=args.debug,
    )
    return Runtime(game_app, chart, settings, input_source)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    validate_args(parser, args)
    try:
        runtime = create_runtime(args)
        if args.debug:
            print(
                f"[drumcoach] mode={args.mode} chart={runtime.chart.name!r} "
                f"notes={len(runtime.chart.notes)} bpm={runtime.chart.bpm:g}"
            )
        summary = runtime.app.run()
        logger = runtime.app.logger
        if logger is not None:
            print(f"Events:  {logger.events_path}")
            print(f"Summary: {logger.summary_path}")
        if args.debug:
            print(f"[drumcoach] final summary: {summary}")
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        if args.debug:
            raise
        print(f"drumcoach: error: {exc}", file=sys.stderr)
        return 2


__all__ = [
    "MODES",
    "DEFAULT_POSE_MODEL",
    "Runtime",
    "build_parser",
    "create_runtime",
    "main",
    "validate_args",
]
