"""MediaPipe Tasks pose/hand keypoint tracking with lazy optional imports.

MediaPipe 0.10.31+ no longer exposes ``mp.solutions``.  This module therefore
uses the supported Tasks API and accepts downloaded ``.task`` model files.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path
import time
from typing import Any


POSE_LANDMARK_NAMES = (
    "nose",
    "left_eye_inner", "left_eye", "left_eye_outer",
    "right_eye_inner", "right_eye", "right_eye_outer",
    "left_ear", "right_ear", "mouth_left", "mouth_right",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_pinky", "right_pinky",
    "left_index", "right_index", "left_thumb", "right_thumb",
    "left_hip", "right_hip", "left_knee", "right_knee",
    "left_ankle", "right_ankle", "left_heel", "right_heel",
    "left_foot_index", "right_foot_index",
)
HAND_LANDMARK_NAMES = (
    "wrist",
    "thumb_cmc", "thumb_mcp", "thumb_ip", "thumb_tip",
    "index_mcp", "index_pip", "index_dip", "index_tip",
    "middle_mcp", "middle_pip", "middle_dip", "middle_tip",
    "ring_mcp", "ring_pip", "ring_dip", "ring_tip",
    "pinky_mcp", "pinky_pip", "pinky_dip", "pinky_tip",
)

POSE_CONNECTIONS = (
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16),
    (11, 23), (12, 24), (23, 24), (23, 25), (25, 27),
    (24, 26), (26, 28),
)
HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


class KeypointTrackerError(RuntimeError):
    pass


def _landmark_dict(landmark: object, index: int, names: tuple[str, ...], width: int, height: int) -> dict[str, Any]:
    x = float(getattr(landmark, "x", 0.0))
    y = float(getattr(landmark, "y", 0.0))
    return {
        "index": index,
        "name": names[index] if index < len(names) else str(index),
        "x": x,
        "y": y,
        "z": float(getattr(landmark, "z", 0.0)),
        "pixel_x": int(round(x * width)),
        "pixel_y": int(round(y * height)),
        "visibility": float(getattr(landmark, "visibility", 1.0) or 0.0),
        "presence": float(getattr(landmark, "presence", 1.0) or 0.0),
    }


class PoseTracker:
    """Run MediaPipe Pose Landmarker and optionally Hand Landmarker on BGR frames."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        hand_model_path: str | Path | None = None,
        num_poses: int = 1,
        num_hands: int = 2,
        min_pose_detection_confidence: float = 0.5,
        min_pose_presence_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
        min_hand_detection_confidence: float = 0.5,
        min_hand_presence_confidence: float = 0.5,
        pose_detector: object | None = None,
        hand_detector: object | None = None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.model_path = Path(model_path).expanduser() if model_path else None
        self.hand_model_path = (
            Path(hand_model_path).expanduser() if hand_model_path else None
        )
        self.num_poses = max(1, int(num_poses))
        self.num_hands = max(1, int(num_hands))
        self.min_pose_detection_confidence = float(min_pose_detection_confidence)
        self.min_pose_presence_confidence = float(min_pose_presence_confidence)
        self.min_tracking_confidence = float(min_tracking_confidence)
        self.min_hand_detection_confidence = float(min_hand_detection_confidence)
        self.min_hand_presence_confidence = float(min_hand_presence_confidence)
        self._pose_detector = pose_detector
        self._hand_detector = hand_detector
        self._clock = clock
        self._origin_s = clock()
        self._last_timestamp_ms = -1
        self._mp: Any | None = None

    @staticmethod
    def available() -> bool:
        return importlib.util.find_spec("mediapipe") is not None

    @staticmethod
    def _dependencies() -> tuple[Any, Any]:
        try:
            import cv2  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - optional local dependency
            raise KeypointTrackerError(
                "Keypoint tracking requires OpenCV (cv2); install with "
                "'python -m pip install -r requirements-vision.txt'."
            ) from exc
        try:
            import mediapipe as mp  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - optional local dependency
            raise KeypointTrackerError(
                "Keypoint tracking requires MediaPipe; install with "
                "'python -m pip install -r requirements-vision.txt'."
            ) from exc
        if not hasattr(mp, "tasks"):
            raise KeypointTrackerError(
                "Installed MediaPipe has no Tasks API; install a current mediapipe release."
            )
        return cv2, mp

    @staticmethod
    def _check_model(path: Path | None, label: str) -> Path:
        if path is None:
            raise KeypointTrackerError(
                f"{label} model path is required; provide a downloaded MediaPipe .task file."
            )
        if not path.is_file():
            raise KeypointTrackerError(f"{label} model file not found: {path}")
        return path

    @property
    def started(self) -> bool:
        return self._pose_detector is not None or self._hand_detector is not None

    def start(self) -> "PoseTracker":
        _, mp = self._dependencies()
        self._mp = mp
        vision = mp.tasks.vision
        base_options = mp.tasks.BaseOptions
        running_mode = vision.RunningMode.VIDEO

        if self._pose_detector is None and self.model_path is not None:
            model = self._check_model(self.model_path, "pose")
            options = vision.PoseLandmarkerOptions(
                base_options=base_options(model_asset_path=str(model)),
                running_mode=running_mode,
                num_poses=self.num_poses,
                min_pose_detection_confidence=self.min_pose_detection_confidence,
                min_pose_presence_confidence=self.min_pose_presence_confidence,
                min_tracking_confidence=self.min_tracking_confidence,
                output_segmentation_masks=False,
            )
            self._pose_detector = vision.PoseLandmarker.create_from_options(options)

        if self._hand_detector is None and self.hand_model_path is not None:
            model = self._check_model(self.hand_model_path, "hand")
            options = vision.HandLandmarkerOptions(
                base_options=base_options(model_asset_path=str(model)),
                running_mode=running_mode,
                num_hands=self.num_hands,
                min_hand_detection_confidence=self.min_hand_detection_confidence,
                min_hand_presence_confidence=self.min_hand_presence_confidence,
                min_tracking_confidence=self.min_tracking_confidence,
            )
            self._hand_detector = vision.HandLandmarker.create_from_options(options)

        if not self.started:
            raise KeypointTrackerError(
                "No keypoint model configured; pass model_path and/or hand_model_path."
            )
        self._origin_s = self._clock()
        self._last_timestamp_ms = -1
        return self

    def _timestamp(self, timestamp_ms: int | None) -> int:
        timestamp = (
            int(timestamp_ms)
            if timestamp_ms is not None
            else int((self._clock() - self._origin_s) * 1000)
        )
        # MediaPipe VIDEO mode requires strictly monotonically increasing ms.
        timestamp = max(timestamp, self._last_timestamp_ms + 1)
        self._last_timestamp_ms = timestamp
        return timestamp

    def process_frame(self, frame: Any, timestamp_ms: int | None = None) -> dict[str, Any]:
        """Recognize body and/or hand keypoints from one OpenCV BGR frame."""

        camera_ts = getattr(frame, "ts_ms", None)
        image = getattr(frame, "image", frame)
        if image is None:
            return {
                "detected": False,
                "pose_detected": False,
                "hand_detected": False,
                "timestamp_ms": timestamp_ms,
                "poses": [],
                "hands": [],
                "wrists": {},
            }
        if not self.started:
            self.start()
        cv2, mp = self._dependencies()
        self._mp = mp
        timestamp = self._timestamp(timestamp_ms if timestamp_ms is not None else camera_ts)
        height, width = image.shape[:2]
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        poses: list[dict[str, Any]] = []
        if self._pose_detector is not None:
            result = self._pose_detector.detect_for_video(mp_image, timestamp)
            world_sets = getattr(result, "pose_world_landmarks", ()) or ()
            for pose_index, landmarks in enumerate(getattr(result, "pose_landmarks", ()) or ()):
                keypoints = [
                    _landmark_dict(item, index, POSE_LANDMARK_NAMES, width, height)
                    for index, item in enumerate(landmarks)
                ]
                world_landmarks = world_sets[pose_index] if pose_index < len(world_sets) else ()
                poses.append(
                    {
                        "index": pose_index,
                        "landmarks": keypoints,
                        "world_landmarks": [
                            {
                                "index": index,
                                "name": POSE_LANDMARK_NAMES[index]
                                if index < len(POSE_LANDMARK_NAMES)
                                else str(index),
                                "x": float(getattr(item, "x", 0.0)),
                                "y": float(getattr(item, "y", 0.0)),
                                "z": float(getattr(item, "z", 0.0)),
                                "visibility": float(getattr(item, "visibility", 1.0) or 0.0),
                            }
                            for index, item in enumerate(world_landmarks)
                        ],
                    }
                )

        hands: list[dict[str, Any]] = []
        if self._hand_detector is not None:
            result = self._hand_detector.detect_for_video(mp_image, timestamp)
            handedness_sets = getattr(result, "handedness", ()) or ()
            world_sets = getattr(result, "hand_world_landmarks", ()) or ()
            for hand_index, landmarks in enumerate(getattr(result, "hand_landmarks", ()) or ()):
                categories = handedness_sets[hand_index] if hand_index < len(handedness_sets) else ()
                category = categories[0] if categories else None
                hands.append(
                    {
                        "index": hand_index,
                        "handedness": getattr(category, "category_name", None),
                        "handedness_score": float(getattr(category, "score", 0.0) or 0.0),
                        "landmarks": [
                            _landmark_dict(item, index, HAND_LANDMARK_NAMES, width, height)
                            for index, item in enumerate(landmarks)
                        ],
                        "world_landmarks": [
                            {
                                "index": index,
                                "name": HAND_LANDMARK_NAMES[index]
                                if index < len(HAND_LANDMARK_NAMES)
                                else str(index),
                                "x": float(getattr(item, "x", 0.0)),
                                "y": float(getattr(item, "y", 0.0)),
                                "z": float(getattr(item, "z", 0.0)),
                            }
                            for index, item in enumerate(
                                world_sets[hand_index] if hand_index < len(world_sets) else ()
                            )
                        ],
                    }
                )

        wrists: dict[str, dict[str, Any]] = {}
        if poses and len(poses[0]["landmarks"]) > 16:
            wrists["left"] = poses[0]["landmarks"][15]
            wrists["right"] = poses[0]["landmarks"][16]
        for hand in hands:
            label = str(hand.get("handedness") or f"hand_{hand['index']}").lower()
            if hand["landmarks"]:
                wrists[f"{label}_hand"] = hand["landmarks"][0]

        return {
            "detected": bool(poses or hands),
            "pose_detected": bool(poses),
            "hand_detected": bool(hands),
            "timestamp_ms": timestamp,
            "frame_size": (width, height),
            "poses": poses,
            "hands": hands,
            "wrists": wrists,
        }

    update_frame = process_frame

    @staticmethod
    def draw_keypoints(
        frame: Any,
        result: dict[str, Any],
        *,
        pose_color: tuple[int, int, int] = (0, 255, 0),
        hand_color: tuple[int, int, int] = (255, 0, 255),
        copy: bool = False,
    ) -> Any:
        try:
            import cv2  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - optional local dependency
            raise KeypointTrackerError(
                "Drawing keypoints requires OpenCV (cv2); install with "
                "'python -m pip install -r requirements-vision.txt'."
            ) from exc
        output = frame.copy() if copy else frame

        def draw_set(landmarks: list[dict[str, Any]], connections: tuple[tuple[int, int], ...], color: tuple[int, int, int]) -> None:
            for start, end in connections:
                if start < len(landmarks) and end < len(landmarks):
                    p1 = (landmarks[start]["pixel_x"], landmarks[start]["pixel_y"])
                    p2 = (landmarks[end]["pixel_x"], landmarks[end]["pixel_y"])
                    cv2.line(output, p1, p2, color, 2)
            for landmark in landmarks:
                cv2.circle(
                    output,
                    (landmark["pixel_x"], landmark["pixel_y"]),
                    3,
                    color,
                    -1,
                )

        for pose in result.get("poses", ()):
            draw_set(pose.get("landmarks", []), POSE_CONNECTIONS, pose_color)
        for hand in result.get("hands", ()):
            draw_set(hand.get("landmarks", []), HAND_CONNECTIONS, hand_color)
        return output

    def close(self) -> None:
        for detector in (self._pose_detector, self._hand_detector):
            if detector is not None and hasattr(detector, "close"):
                detector.close()
        self._pose_detector = None
        self._hand_detector = None

    def __enter__(self) -> "PoseTracker":
        return self.start()

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()


class HandTracker(PoseTracker):
    """Hand-only convenience wrapper using a Hand Landmarker ``.task`` model."""

    def __init__(self, model_path: str | Path, **kwargs: Any) -> None:
        super().__init__(model_path=None, hand_model_path=model_path, **kwargs)


PoseHandTracker = PoseTracker


__all__ = [
    "HAND_CONNECTIONS",
    "HAND_LANDMARK_NAMES",
    "HandTracker",
    "KeypointTrackerError",
    "POSE_CONNECTIONS",
    "POSE_LANDMARK_NAMES",
    "PoseHandTracker",
    "PoseTracker",
]
