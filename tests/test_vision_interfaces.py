from __future__ import annotations

from types import SimpleNamespace

from drumcoach.vision.pose_tracker import PoseTracker


class FakeFrame:
    shape = (100, 200, 3)


class FakeCV2:
    COLOR_BGR2RGB = 1

    @staticmethod
    def cvtColor(frame: object, code: int) -> object:
        assert code == 1
        return frame


class FakeMP:
    class ImageFormat:
        SRGB = "srgb"

    class Image:
        def __init__(self, *, image_format: str, data: object) -> None:
            self.image_format = image_format
            self.data = data


class FakePoseDetector:
    def __init__(self) -> None:
        self.timestamps: list[int] = []

    def detect_for_video(self, image: object, timestamp: int) -> object:
        self.timestamps.append(timestamp)
        landmarks = [
            SimpleNamespace(x=index / 100, y=index / 100, z=0, visibility=0.9, presence=1)
            for index in range(33)
        ]
        return SimpleNamespace(
            pose_landmarks=[landmarks],
            pose_world_landmarks=[landmarks],
        )


def test_pose_tracker_extracts_wrists_and_monotonic_timestamps(monkeypatch) -> None:
    detector = FakePoseDetector()
    tracker = PoseTracker(pose_detector=detector)
    monkeypatch.setattr(PoseTracker, "_dependencies", staticmethod(lambda: (FakeCV2, FakeMP)))

    first = tracker.process_frame(FakeFrame(), timestamp_ms=10)
    second = tracker.process_frame(FakeFrame(), timestamp_ms=10)

    assert first["pose_detected"] is True
    assert first["wrists"]["left"]["name"] == "left_wrist"
    assert first["wrists"]["left"]["pixel_x"] == 30
    assert detector.timestamps == [10, 11]
    assert second["timestamp_ms"] == 11
