"""Optional camera, color-marker, and MediaPipe Tasks keypoint tracking."""

from .camera import Camera, CameraError, CameraFrame, CameraSource
from .color_tracker import (
    ColorMarkerTracker,
    ColorTrackResult,
    ColorTracker,
    MultiColorMarkerTracker,
    MultiColorTrackResult,
    TrackedColorMarker,
    TrajectoryTracker,
)
from .pose_tracker import HandTracker, KeypointTrackerError, PoseHandTracker, PoseTracker

__all__ = [
    "Camera",
    "CameraError",
    "CameraFrame",
    "CameraSource",
    "ColorMarkerTracker",
    "ColorTrackResult",
    "ColorTracker",
    "MultiColorMarkerTracker",
    "MultiColorTrackResult",
    "TrackedColorMarker",
    "HandTracker",
    "KeypointTrackerError",
    "PoseHandTracker",
    "PoseTracker",
    "TrajectoryTracker",
]
