"""Download the official MediaPipe Pose Landmarker model safely.

The download is first written to a temporary file in the destination
directory.  Only a complete, non-empty response is atomically moved into place.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


POSE_LANDMARKER_LITE_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = PROJECT_ROOT / "models" / "pose_landmarker_lite.task"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download the official MediaPipe Pose Landmarker Lite model."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"destination file (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="replace an existing non-empty model file",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="network timeout in seconds (default: 60)",
    )
    return parser


def download_model(url: str, destination: Path, *, timeout: float = 60.0) -> int:
    """Download *url* and atomically replace *destination*.

    Returns the number of downloaded bytes.  A failed or partial download never
    replaces an existing destination.
    """

    if timeout <= 0:
        raise ValueError("timeout must be greater than zero")

    destination = destination.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)

    try:
        request = Request(
            url,
            headers={
                "Accept-Encoding": "identity",
                "User-Agent": "AI-Drum-Coach-model-downloader/1.0",
            },
        )
        with urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if status is not None and not 200 <= int(status) < 300:
                raise OSError(f"model server returned HTTP {status}")

            length_header = response.headers.get("Content-Length")
            expected_length = (
                int(length_header)
                if length_header is not None and length_header.isdigit()
                else None
            )
            with temporary_path.open("wb") as output:
                shutil.copyfileobj(response, output, length=1024 * 1024)
                output.flush()
                os.fsync(output.fileno())

        actual_length = temporary_path.stat().st_size
        if actual_length <= 0:
            raise OSError("model server returned an empty file")
        if expected_length is not None and actual_length != expected_length:
            raise OSError(
                "incomplete model download: "
                f"expected {expected_length} bytes, received {actual_length}"
            )

        os.replace(temporary_path, destination)
        return actual_length
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output = args.output.expanduser().resolve()

    if output.is_file() and output.stat().st_size > 0 and not args.force:
        print(f"Model already exists: {output}")
        print("Use --force only when you intentionally want to download it again.")
        return 0
    if output.exists() and not output.is_file():
        print(f"error: output is not a file path: {output}", file=sys.stderr)
        return 2

    print(f"Downloading official Pose Landmarker Lite model to:\n  {output}")
    try:
        size = download_model(
            POSE_LANDMARKER_LITE_URL,
            output,
            timeout=args.timeout,
        )
    except (HTTPError, URLError, OSError, ValueError) as exc:
        print(f"error: model download failed: {exc}", file=sys.stderr)
        print(
            "Check the network, then run this command again. "
            "No partial model was installed.",
            file=sys.stderr,
        )
        return 1

    print(f"Done: {size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
