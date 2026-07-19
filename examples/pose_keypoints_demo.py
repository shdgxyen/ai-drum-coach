"""Live camera pose-keypoint lesson for AI Drum Coach.

The project PoseTracker is an adapter around
`mp.tasks.vision.PoseLandmarker` in `RunningMode.VIDEO`.  It returns the
33 MediaPipe body landmarks and convenient left/right wrist points.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DEFAULT_MODEL = PROJECT_ROOT / "models" / "pose_landmarker_lite.task"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Open a camera and draw MediaPipe pose keypoints."
    )
    parser.add_argument("--camera", type=int, default=0, help="camera index")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=float, default=30.0)
    parser.add_argument(
        "--backend",
        choices=("auto", "dshow", "msmf"),
        default="auto",
        help="OpenCV camera backend; dshow can help on Windows",
    )
    parser.add_argument(
        "--list-cameras",
        action="store_true",
        help="probe camera indices, print working ones, and exit",
    )
    parser.add_argument(
        "--probe-max",
        type=int,
        default=5,
        help="highest index checked by --list-cameras",
    )
    parser.add_argument(
        "--no-mirror",
        action="store_true",
        help="do not mirror the preview",
    )
    return parser


def _load_cv2():
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV is missing. Activate .venv and run: "
            "python -m pip install -r requirements-vision.txt"
        ) from exc
    return cv2


def _backend_id(cv2, name: str) -> int | None:
    if name == "dshow":
        return cv2.CAP_DSHOW
    if name == "msmf":
        return cv2.CAP_MSMF
    return None


def probe_cameras(cv2, backend: int | None, maximum: int) -> int:
    found: list[int] = []
    print(f"Probing camera indices 0..{max(0, maximum)}")
    for index in range(max(0, maximum) + 1):
        capture = (
            cv2.VideoCapture(index)
            if backend is None
            else cv2.VideoCapture(index, backend)
        )
        try:
            if not capture.isOpened():
                continue
            ok, frame = capture.read()
            if ok and frame is not None:
                height, width = frame.shape[:2]
                found.append(index)
                print(f"  camera {index}: OK ({width}x{height})")
        finally:
            capture.release()
    if not found:
        print(
            "No working camera found. Check Windows camera privacy, close "
            "other camera apps, and retry with --backend dshow."
        )
        return 1
    print("Use one of these indices with --camera:", ", ".join(map(str, found)))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cv2 = _load_cv2()
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    backend = _backend_id(cv2, args.backend)

    if args.list_cameras:
        return probe_cameras(cv2, backend, args.probe_max)

    model = args.model.expanduser().resolve()
    if not model.is_file():
        print(f"error: pose model not found: {model}", file=sys.stderr)
        print(
            r"Download it first: python scripts\download_models.py",
            file=sys.stderr,
        )
        return 2

    try:
        from drumcoach.vision.camera import CameraError, CameraSource
        from drumcoach.vision.pose_tracker import KeypointTrackerError, PoseTracker
    except ImportError as exc:
        print(
            "error: run this example from the AI Drum Coach project folder.",
            file=sys.stderr,
        )
        print(f"details: {exc}", file=sys.stderr)
        return 2

    camera = CameraSource(
        args.camera,
        width=args.width,
        height=args.height,
        fps=args.fps,
        backend=backend,
    )
    tracker = PoseTracker(model_path=model)

    try:
        camera.open()
        tracker.start()
    except (CameraError, KeypointTrackerError, RuntimeError) as exc:
        camera.close()
        tracker.close()
        print(f"error: {exc}", file=sys.stderr)
        print(
            "Verify the vision packages with: "
            "python -c \"import cv2, mediapipe; "
            "print(cv2.__version__, mediapipe.__version__)\"",
            file=sys.stderr,
        )
        return 2

    print("Camera started. Keep upper body and both wrists visible.")
    print("Press Q or Esc in the preview window to exit.")
    consecutive_read_failures = 0
    try:
        while True:
            camera_frame = camera.read_frame()
            if camera_frame is None:
                consecutive_read_failures += 1
                if consecutive_read_failures >= 30:
                    raise CameraError(
                        "camera opened but did not return frames; try another "
                        "index or --backend dshow"
                    )
                continue
            consecutive_read_failures = 0

            result = tracker.process_frame(
                camera_frame.image,
                timestamp_ms=camera_frame.ts_ms,
            )
            canvas = tracker.draw_keypoints(
                camera_frame.image,
                result,
                copy=True,
            )

            status = "POSE DETECTED" if result["pose_detected"] else "NO POSE"
            color = (0, 220, 0) if result["pose_detected"] else (0, 0, 255)
            cv2.putText(
                canvas,
                status,
                (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                color,
                2,
            )
            y = 68
            for side in ("left", "right"):
                wrist = result["wrists"].get(side)
                if wrist is None:
                    continue
                label = (
                    f"{side} wrist: "
                    f"({wrist['pixel_x']}, {wrist['pixel_y']}) "
                    f"visibility={wrist['visibility']:.2f}"
                )
                cv2.putText(
                    canvas,
                    label,
                    (20, y),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (255, 255, 255),
                    1,
                )
                y += 26

            if not args.no_mirror:
                canvas = cv2.flip(canvas, 1)
            cv2.imshow("AI Drum Coach - Pose Keypoints", canvas)
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q"), ord("Q")):
                break
    except (CameraError, KeypointTrackerError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        tracker.close()
        camera.close()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
