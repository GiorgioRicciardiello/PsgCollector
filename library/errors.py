"""
Custom exception hierarchy for PsgCollector.

All domain-level errors inherit from ToolError so callers can catch
a single base type for application-level failures while distinguishing
ffmpeg failures from segment-discovery failures.
"""


class ToolError(Exception):
    """Base exception for all PsgCollector domain errors."""


class FfmpegError(ToolError):
    """Raised when ffmpeg or ffprobe exits with a non-zero return code."""


class SegmentError(ToolError):
    """Raised when segment discovery or validation fails unrecoverably."""
