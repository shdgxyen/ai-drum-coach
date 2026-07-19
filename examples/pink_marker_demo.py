"""Live camera demo for detecting pink tape on a drumstick."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Detect pink tape with OpenCV.")
    parser.add_argument("--camera", type=int, default=0, help="camera index")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=float, default=30.0)
    parser.add_argument("--min-area", type=float, default=120.0)
    parser.add_argument("--h-min", type=int, default=145)
    parser.add_argument("--h-max", type=int, default=179)
    parser.add_argument("--s-min", type=int, default=45)
    parser.add_argument("--v-min", type=int, default=70)
    parser.add_argument("--no-mirror", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import cv2  # type: ignore[import-not-found]

        from drumcoach.vision.camera import CameraError, CameraSource
        from drumcoach.vision.color_tracker import MultiColorMarkerTracker
    except ImportError as exc:
        print("缺少视觉依赖，请运行：python -m pip install -r requirements-vision.txt")
        print(f"详细信息：{exc}", file=sys.stderr)
        return 2

    tracker = MultiColorMarkerTracker(
        lower_hsv=(args.h_min, args.s_min, args.v_min),
        upper_hsv=(args.h_max, 255, 255),
        min_area=args.min_area,
        history_size=90,
        morphology_kernel=5,
        max_markers=2,
    )
    camera = CameraSource(
        args.camera,
        width=args.width,
        height=args.height,
        fps=args.fps,
        backend=getattr(cv2, "CAP_AVFOUNDATION", None) if sys.platform == "darwin" else None,
    )

    try:
        camera.open()
    except CameraError as exc:
        print(f"摄像头启动失败：{exc}", file=sys.stderr)
        if sys.platform == "darwin":
            print("请在 系统设置 > 隐私与安全性 > 相机 中允许 Codex/终端访问相机。", file=sys.stderr)
        return 2

    print("摄像头已启动：把粉色贴纸放进画面；按 Q 或 Esc 退出，按 C 清除轨迹。")
    print(f"HSV=({args.h_min},{args.s_min},{args.v_min})..({args.h_max},255,255)")
    read_failures = 0
    try:
        while True:
            camera_frame = camera.read_frame()
            if camera_frame is None:
                read_failures += 1
                if read_failures >= 30:
                    raise CameraError("摄像头已打开，但连续 30 帧没有图像")
                continue
            read_failures = 0

            frame = camera_frame.image
            result = tracker.track_many(camera_frame)
            marker_colors = ((0, 255, 0), (255, 200, 0))
            canvas = tracker.draw_trajectories(
                frame, colors=marker_colors, copy=True
            )
            mask = tracker.create_mask(frame)

            for marker in result.markers:
                marker_color = marker_colors[marker.track_id % len(marker_colors)]
                center = (int(marker.point.x), int(marker.point.y))
                cv2.circle(canvas, center, max(8, int(marker.radius)), marker_color, 3)
                label = f"STICK {marker.track_id + 1}  area={marker.area:.0f}"
                if marker.speed_px_s is not None:
                    label += f"  speed={marker.speed_px_s:.0f}px/s"
                label_y = max(25, center[1] - max(12, int(marker.radius)) - 8)
                cv2.putText(
                    canvas,
                    label,
                    (max(5, center[0] - 50), label_y),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    marker_color,
                    2,
                )

            if result.count == 2:
                status = "2 PINK MARKERS DETECTED"
                color = (0, 255, 0)
            elif result.count == 1:
                status = "1/2 MARKERS - SHOW THE SECOND STICK"
                color = (0, 200, 255)
            else:
                status = "0/2 MARKERS - NO PINK DETECTED"
                color = (0, 0, 255)

            cv2.rectangle(canvas, (8, 8), (min(canvas.shape[1] - 8, 720), 55), (0, 0, 0), -1)
            cv2.putText(canvas, status, (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.75, color, 2)

            preview_width = min(320, canvas.shape[1] // 3)
            preview_height = max(1, int(mask.shape[0] * preview_width / mask.shape[1]))
            mask_preview = cv2.cvtColor(
                cv2.resize(mask, (preview_width, preview_height)), cv2.COLOR_GRAY2BGR
            )
            canvas[-preview_height:, -preview_width:] = mask_preview
            cv2.putText(
                canvas,
                "PINK MASK",
                (canvas.shape[1] - preview_width + 8, canvas.shape[0] - preview_height + 24),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 255, 255),
                2,
            )

            if not args.no_mirror:
                canvas = cv2.flip(canvas, 1)
            cv2.imshow("AI Drum Coach - Pink Marker", canvas)
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q"), 27):
                break
            if key in (ord("c"), ord("C")):
                tracker.clear()
    except CameraError as exc:
        print(f"运行失败：{exc}", file=sys.stderr)
        return 2
    finally:
        camera.close()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
