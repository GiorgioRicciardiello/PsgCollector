"""
PSG video segment concatenation via the ffmpeg concat demuxer.

Segments are concatenated losslessly (stream copy, no re-encoding) into
a single AVI file.  Input segments are AVI files produced by Compumedics
PSG systems (e.g. CMVideo00001.avi … CMVideo00098.avi).

Assumptions
-----------
- Output container is AVI, matching the input format; all input codecs
  (H.264 video, pcm_mulaw audio) are natively supported.
- Segment filenames contain at least one contiguous digit group used as
  the sequence index.
- Gaps in the numeric sequence (missing segments) are skipped with a
  WARNING; the concatenation proceeds on the remaining files.

Complexity
----------
Time:  O(N) file discovery + O(total_bytes) for the ffmpeg mux pass.
Space: O(N) for the in-memory segment list; no frame-level buffering.
"""

import logging
import re
import subprocess
from pathlib import Path

from config.config import PsgCollectorConfig
from library.errors import FfmpegError, SegmentError
from library.reader.video_probe import VideoMetadata, probe_video, validate_segments


class VideoConcatenator:
    """
    Concatenate numerically ordered video segments into a single MP4.

    Parameters
    ----------
    config:
        PsgCollectorConfig instance providing all path and runtime options.
    logger:
        Pre-configured logger (see library.logger.setup_logger).
    """

    def __init__(self, config: PsgCollectorConfig, logger: logging.Logger) -> None:
        """
        Initialise and validate directory paths.

        Raises
        ------
        ToolError
            If input_dir does not exist.
        """
        self._config = config
        self._logger = logger

        if not config.input_dir.exists():
            from library.errors import ToolError
            raise ToolError(f"Input directory does not exist: {config.input_dir}")

        config.output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def concatenate(self) -> Path:
        """
        Orchestrate the full concatenation pipeline.

        Steps:
          1. Discover and sort segments; warn on gaps.
          2. Probe each segment with ffprobe; validate consistency.
          3. Write ffmpeg concat manifest.
          4. Run ffmpeg stream-copy mux into MP4.

        Returns
        -------
        Path
            Absolute path to the output MP4 file.

        Raises
        ------
        SegmentError
            If no usable segments are found.
        FfmpegError
            If ffmpeg exits with a non-zero return code.
        """
        segments = self._collect_segments()

        self._logger.info(
            "Found %d segment(s) in %s", len(segments), self._config.input_dir
        )

        probed = self._probe_all(segments)
        total_duration = sum(m.duration_s for m in probed)
        self._logger.info(
            "Total estimated duration: %.1f s (%.2f h)",
            total_duration,
            total_duration / 3600,
        )

        validate_segments(probed, self._logger)

        concat_file = self._write_concat_file(segments)
        output_path = self._config.output_dir / f"{self._config.subject_id}.avi"

        self._run_ffmpeg(concat_file, output_path)

        self._logger.info("Output written to: %s", output_path)
        return output_path

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _numeric_sort_key(path: Path) -> int:
        """
        Extract first integer from filename stem for numeric ordering.

        Parameters
        ----------
        path:
            Path whose stem is searched for a digit sequence.

        Returns
        -------
        int
            First contiguous integer found in the stem.

        Raises
        ------
        SegmentError
            If no digit sequence is present in the filename.
        """
        match = re.search(r"\d+", path.stem)
        if match is None:
            raise SegmentError(
                f"No numeric index found in filename: {path.name}"
            )
        return int(match.group())

    def _collect_segments(self) -> list[Path]:
        """
        Discover, sort, and gap-check segment files.

        Files matching config.segment_glob in config.input_dir are
        sorted by their embedded numeric index.  Non-contiguous indices
        are logged as WARNINGs; the function returns only files that
        are present on disk (no filtering by expected indices).

        Returns
        -------
        list[Path]
            Numerically sorted list of existing segment paths.

        Raises
        ------
        SegmentError
            If no segment files are found.
        """
        raw = list(self._config.input_dir.glob(self._config.segment_glob))

        if not raw:
            raise SegmentError(
                f"No files matching '{self._config.segment_glob}' "
                f"in {self._config.input_dir}"
            )

        sorted_segments = sorted(raw, key=self._numeric_sort_key)
        indices = [self._numeric_sort_key(p) for p in sorted_segments]

        # Gap detection: report every expected index that is absent.
        expected_range = range(indices[0], indices[-1] + 1)
        index_set = set(indices)
        for expected_idx in expected_range:
            if expected_idx not in index_set:
                self._logger.warning(
                    "Missing segment index %d — skipping", expected_idx
                )

        return sorted_segments

    def _probe_all(self, segments: list[Path]) -> list[VideoMetadata]:
        """
        Run ffprobe on every segment and return ordered metadata.

        Individual probe failures are logged as WARNINGs and the
        corresponding segment is skipped (non-fatal).

        Parameters
        ----------
        segments:
            Ordered list of segment paths.

        Returns
        -------
        list[VideoMetadata]
            Metadata for all successfully probed segments.
        """
        results: list[VideoMetadata] = []
        for path in segments:
            try:
                meta = probe_video(path, self._config.ffprobe_path)
                results.append(meta)
            except FfmpegError as exc:
                self._logger.warning("ffprobe failed for %s: %s", path.name, exc)
        return results

    def _write_concat_file(self, segments: list[Path]) -> Path:
        """
        Write the ffmpeg concat demuxer manifest to output_dir.

        Each line has the form::

            file '/posix/path/to/segment.avi'

        Parameters
        ----------
        segments:
            Ordered segment paths to include in the manifest.

        Returns
        -------
        Path
            Path to the written concat_list.txt file.
        """
        concat_file = self._config.output_dir / "concat_list.txt"

        with concat_file.open("w", encoding="utf-8") as fh:
            for seg in segments:
                fh.write(f"file '{seg.as_posix()}'\n")

        self._logger.debug(
            "Concat manifest written: %d entries → %s",
            len(segments),
            concat_file,
        )
        return concat_file

    def _run_ffmpeg(self, concat_file: Path, output_path: Path) -> None:
        """
        Execute ffmpeg stream-copy concatenation into an MP4 container.

        Parameters
        ----------
        concat_file:
            Path to the ffmpeg concat manifest produced by
            _write_concat_file.
        output_path:
            Destination MP4 file path.

        Raises
        ------
        FfmpegError
            If ffmpeg exits with a non-zero return code.
        """
        cmd = [
            str(self._config.ffmpeg_path),
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy",
            str(output_path),
        ]

        self._logger.debug("Running ffmpeg: %s", " ".join(cmd))

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            raise FfmpegError(
                f"ffmpeg failed (exit {result.returncode}):\n"
                f"{result.stderr.strip()}"
            )
