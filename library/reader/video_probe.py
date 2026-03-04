"""
ffprobe wrapper for PSG video segment inspection.

Provides VideoMetadata extraction via probe_video() and cross-segment
consistency validation via validate_segments().

Mathematical notes
------------------
fps is derived from the rational r_frame_rate stream field, evaluated
as numerator / denominator. This is the container-reported frame rate
and may differ from the average frame rate (avg_frame_rate) for
variable-rate streams. PSG camera feeds are expected to be constant-rate.

Assumptions
-----------
- Input files are well-formed AVI containers readable by ffprobe 8.x.
- Video streams are at index 0 or are the first video stream in the file.
- Duration is available from the stream metadata (not container-level only).
"""

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from library.errors import FfmpegError


@dataclass
class VideoMetadata:
    """
    Metadata extracted from a single video segment via ffprobe.

    Attributes
    ----------
    path:
        Absolute path to the source file.
    codec_name:
        Short codec identifier (e.g. 'h264', 'mpeg4').
    width:
        Frame width in pixels.
    height:
        Frame height in pixels.
    fps:
        Frames per second, derived from r_frame_rate rational field.
    duration_s:
        Stream duration in seconds. 0.0 if not reported by container.
    bit_rate:
        Stream bit rate in bits/second. 0 if not reported.
    """

    path: Path
    codec_name: str
    width: int
    height: int
    fps: float
    duration_s: float
    bit_rate: int


def probe_video(path: Path, ffprobe_path: Path) -> VideoMetadata:
    """
    Run ffprobe on *path* and return a VideoMetadata instance.

    Parameters
    ----------
    path:
        Path to the video file to probe.
    ffprobe_path:
        Absolute path to the ffprobe executable.

    Returns
    -------
    VideoMetadata

    Raises
    ------
    FfmpegError
        If ffprobe exits with a non-zero code or no video stream is found.
    FileNotFoundError
        If *path* does not exist.
    """
    if not path.exists():
        raise FileNotFoundError(f"Segment not found: {path}")

    cmd = [
        str(ffprobe_path),
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        str(path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        raise FfmpegError(
            f"ffprobe failed on {path.name} (exit {result.returncode}):\n"
            f"{result.stderr.strip()}"
        )

    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video_stream = next(
        (s for s in streams if s.get("codec_type") == "video"), None
    )

    if video_stream is None:
        raise FfmpegError(f"No video stream found in {path.name}")

    fps = _parse_rational(video_stream.get("r_frame_rate", "0/1"))
    duration_s = float(video_stream.get("duration", 0.0) or 0.0)
    bit_rate = int(video_stream.get("bit_rate", 0) or 0)

    return VideoMetadata(
        path=path,
        codec_name=video_stream.get("codec_name", "unknown"),
        width=int(video_stream.get("width", 0)),
        height=int(video_stream.get("height", 0)),
        fps=fps,
        duration_s=duration_s,
        bit_rate=bit_rate,
    )


def validate_segments(
    segments: list[VideoMetadata],
    logger: logging.Logger,
) -> None:
    """
    Compare all segment metadata against the first segment.

    Discrepancies in codec, resolution, or fps are logged as WARNINGs
    but do not raise; the caller decides whether to abort.  This is
    intentionally non-fatal because minor fps rounding differences can
    occur in multi-night PSG studies.

    Parameters
    ----------
    segments:
        List of VideoMetadata instances, ordered by segment index.
    logger:
        Logger to receive WARNING messages for each discrepancy found.
    """
    if len(segments) < 2:
        return

    ref = segments[0]

    for meta in segments[1:]:
        name = meta.path.name

        if meta.codec_name != ref.codec_name:
            logger.warning(
                "%s: codec mismatch (expected %s, got %s)",
                name, ref.codec_name, meta.codec_name,
            )
        if meta.width != ref.width or meta.height != ref.height:
            logger.warning(
                "%s: resolution mismatch (expected %dx%d, got %dx%d)",
                name, ref.width, ref.height, meta.width, meta.height,
            )
        if abs(meta.fps - ref.fps) > 0.01:
            logger.warning(
                "%s: fps mismatch (expected %.4f, got %.4f)",
                name, ref.fps, meta.fps,
            )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _parse_rational(rational_str: str) -> float:
    """
    Evaluate an ffprobe rational fraction string (e.g. '30000/1001').

    Parameters
    ----------
    rational_str:
        String of the form 'N/D'.

    Returns
    -------
    float
        N / D, or 0.0 if denominator is zero or string is malformed.
    """
    try:
        num, den = rational_str.split("/")
        den_val = int(den)
        return int(num) / den_val if den_val != 0 else 0.0
    except (ValueError, ZeroDivisionError):
        return 0.0
