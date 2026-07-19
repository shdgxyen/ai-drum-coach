"""Learn drumstick/wrist posture classification from JSONL IMU events.

Without arguments this reads `data/samples/imu_demo.jsonl`.  Pass `--port` to
read the same JSON Lines protocol from an ESP32 over a serial port.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_SAMPLE = PROJECT_ROOT / "data" / "samples" / "imu_demo.jsonl"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Classify normal/flip drumstick posture from offline or serial JSONL."
        )
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--file",
        type=Path,
        help=f"offline JSONL file (default: {DEFAULT_SAMPLE})",
    )
    source.add_argument("--port", help="ESP32 serial port, for example COM3")
    parser.add_argument("--baudrate", type=int, default=115200)
    parser.add_argument("--before-ms", type=int, default=300)
    parser.add_argument("--after-ms", type=int, default=100)
    parser.add_argument("--flip-threshold", type=float, default=25.0)
    parser.add_argument("--strong-threshold", type=float, default=35.0)
    parser.add_argument(
        "--gyro-threshold",
        type=float,
        default=None,
        help="optional |gx|/|gz| flip threshold in degrees/second",
    )
    parser.add_argument(
        "--seconds",
        type=float,
        default=0.0,
        help="serial run duration; 0 means until Ctrl+C",
    )
    parser.add_argument("--verbose", action="store_true")
    return parser


def _format_number(value: float | None, unit: str = "") -> str:
    return "n/a" if value is None else f"{value:.1f}{unit}"


def print_decision(result) -> None:
    analysis = result.analysis
    print(
        f"  RESULT {result.token}: grade={analysis.grade}, "
        f"severity={analysis.severity}, "
        f"roll_delta={_format_number(analysis.roll_delta_deg, ' deg')}, "
        f"gyro_peak={_format_number(analysis.gyro_peak_dps, ' deg/s')}, "
        f"samples={analysis.sample_count}"
    )


class StreamLesson:
    """Connect parsed JSONL events to the project's rolling posture buffer."""

    def __init__(self, analyzer, *, verbose: bool = False) -> None:
        self.analyzer = analyzer
        self.verbose = verbose
        self.hit_count = 0
        self.decision_count = 0
        self.latest_ts_ms = 0

    def handle(self, event) -> None:
        from drumcoach.dataio.schema import HitEvent, ImuEvent

        self.latest_ts_ms = max(self.latest_ts_ms, int(event.ts_ms))
        if isinstance(event, ImuEvent):
            self.analyzer.add_imu(event)
            if self.verbose:
                print(
                    f"IMU ts={int(event.ts_ms):4d} "
                    f"roll={_format_number(event.roll)} "
                    f"gx={_format_number(event.gx)} "
                    f"gz={_format_number(event.gz)}"
                )
        elif isinstance(event, HitEvent):
            self.hit_count += 1
            token = f"hit#{self.hit_count}@{int(event.ts_ms)}ms"
            print(f"HIT    {token} (wait {self.analyzer.window_after_ms} ms)")
            immediate = self.analyzer.submit_hit(event, token=token)
            if immediate is not None:
                print_decision(immediate)
                self.decision_count += 1
        elif self.verbose:
            print(f"EVENT  {event}")

        for result in self.analyzer.poll_ready(self.latest_ts_ms):
            print_decision(result)
            self.decision_count += 1

    def finish(self) -> None:
        for result in self.analyzer.flush_pending():
            print_decision(result)
            self.decision_count += 1


def _new_lesson(args: argparse.Namespace) -> StreamLesson:
    from drumcoach.analysis.posture import PostureAnalyzer

    analyzer = PostureAnalyzer(
        window_before_ms=args.before_ms,
        window_after_ms=args.after_ms,
        wrist_flip_roll_delta_deg=args.flip_threshold,
        wrist_flip_strong_delta_deg=args.strong_threshold,
        gyro_flip_threshold_dps=args.gyro_threshold,
    )
    return StreamLesson(analyzer, verbose=args.verbose)


def run_file(path: Path, args: argparse.Namespace) -> int:
    from drumcoach.sensors.serial_source import parse_serial_line

    path = path.expanduser().resolve()
    if not path.is_file():
        print(f"error: JSONL sample not found: {path}", file=sys.stderr)
        return 2

    lesson = _new_lesson(args)
    invalid_count = 0
    print(f"Reading offline JSONL: {path}")
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            event = parse_serial_line(line)
            if event is None:
                invalid_count += 1
                print(f"warning: ignored invalid JSONL line {line_number}")
                continue
            lesson.handle(event)
    lesson.finish()
    print(
        f"Done: hits={lesson.hit_count}, decisions={lesson.decision_count}, "
        f"invalid_lines={invalid_count}"
    )
    return 0 if lesson.hit_count and lesson.decision_count else 1


def run_serial(port: str, args: argparse.Namespace) -> int:
    from drumcoach.sensors.serial_source import SerialHitSource

    lesson = _new_lesson(args)
    source = SerialHitSource(
        port,
        baudrate=args.baudrate,
        timeout_s=0.01,
        raise_on_error=True,
    )
    try:
        source.start()
    except Exception as exc:
        print(f"error: cannot open {port}: {exc}", file=sys.stderr)
        print(
            r"List ports with: python -m serial.tools.list_ports -v",
            file=sys.stderr,
        )
        return 2

    print(f"Reading {port} at {args.baudrate} baud. Press Ctrl+C to stop.")
    started = time.perf_counter()
    last_device_host_s = started
    try:
        while args.seconds <= 0 or time.perf_counter() - started < args.seconds:
            events = source.poll()
            if events:
                last_device_host_s = time.perf_counter()
                for event in events:
                    lesson.handle(event)
            elif lesson.latest_ts_ms:
                estimated_device_now = lesson.latest_ts_ms + int(
                    (time.perf_counter() - last_device_host_s) * 1000
                )
                for result in lesson.analyzer.poll_ready(estimated_device_now):
                    print_decision(result)
                    lesson.decision_count += 1
            time.sleep(0.01)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        source.close()
    lesson.finish()
    print(f"Done: hits={lesson.hit_count}, decisions={lesson.decision_count}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.before_ms < 0 or args.after_ms < 0:
        print("error: IMU windows cannot be negative", file=sys.stderr)
        return 2
    if args.strong_threshold < args.flip_threshold:
        print(
            "error: --strong-threshold must be >= --flip-threshold",
            file=sys.stderr,
        )
        return 2
    if args.port:
        return run_serial(args.port, args)
    return run_file(args.file or DEFAULT_SAMPLE, args)


if __name__ == "__main__":
    raise SystemExit(main())
