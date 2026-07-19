from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

from drumcoach.app import build_parser, create_runtime, validate_args


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_cli_rejects_non_finite_bpm_at_argument_boundary(value: str) -> None:
    parser = build_parser()

    with pytest.raises(SystemExit) as raised:
        parser.parse_args([f"--bpm={value}"])

    assert raised.value.code == 2


def test_module_cli_validates_without_opening_serial_hardware() -> None:
    environment = os.environ.copy()
    environment["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

    version = subprocess.run(
        [sys.executable, "-m", "drumcoach", "--version"],
        cwd=PROJECT_ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )
    missing_port = subprocess.run(
        [sys.executable, "-m", "drumcoach", "--mode", "serial"],
        cwd=PROJECT_ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=False,
    )

    assert version.returncode == 0
    assert version.stdout.strip() == "drumcoach 0.1.0"
    assert missing_port.returncode == 2
    assert "--port is required" in missing_port.stderr


def test_camera_cli_wires_index_and_model_without_opening_camera(tmp_path: Path) -> None:
    model = tmp_path / "pose_landmarker.task"
    model.write_bytes(b"test model placeholder")
    parser = build_parser()
    args = parser.parse_args(
        [
            "--camera",
            "2",
            "--pose-model",
            str(model),
            "--log-dir",
            str(tmp_path / "logs"),
        ]
    )
    validate_args(parser, args)

    runtime = create_runtime(args)

    assert runtime.app.camera_index == 2
    assert runtime.app.pose_model_path == model
    assert runtime.app.camera_source is None
    assert runtime.app.pose_tracker is None


def test_core_and_vision_interfaces_import_without_optional_camera_packages() -> None:
    """The base Windows install must start even before cv2/MediaPipe are added."""

    code = r'''
import builtins

real_import = builtins.__import__

def blocked_import(name, *args, **kwargs):
    if name.split(".", 1)[0] in {"cv2", "mediapipe"}:
        raise ModuleNotFoundError(f"blocked optional dependency: {name}")
    return real_import(name, *args, **kwargs)

builtins.__import__ = blocked_import
import drumcoach.app
from drumcoach.vision import CameraSource, ColorMarkerTracker, PoseTracker
print(CameraSource.__name__, ColorMarkerTracker.__name__, PoseTracker.__name__)
'''
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "CameraSource ColorMarkerTracker PoseTracker"


def test_windows_lesson_entrypoints_expose_help_without_hardware_or_models() -> None:
    environment = os.environ.copy()
    environment["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    scripts = (
        PROJECT_ROOT / "examples" / "pose_keypoints_demo.py",
        PROJECT_ROOT / "examples" / "imu_posture_demo.py",
    )

    for script in scripts:
        result = subprocess.run(
            [sys.executable, str(script), "--help"],
            cwd=PROJECT_ROOT,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "usage:" in result.stdout.lower()
