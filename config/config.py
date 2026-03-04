"""
Configuration for PsgCollector.

All study-specific settings live here.  main.py and batch_main.py
import get_config() / SUBJECTS and contain no path literals.

PROJECT_ROOT and output root are resolved at import time from this
file's location so the project is self-contained regardless of the
working directory.

To run a different study, edit the *** CONFIGURE HERE *** block below.
For batch processing, edit the SUBJECTS list in batch_main.py.
"""

from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Internal constants — do not edit
# ---------------------------------------------------------------------------
_PROJECT_ROOT: Path = Path(__file__).resolve().parents[1]
_FFMPEG_BIN: Path = _PROJECT_ROOT / "library" / "ffmpeg" / "bin"
_OUTPUT_ROOT: Path = _PROJECT_ROOT / "output"


# ---------------------------------------------------------------------------
# *** CONFIGURE HERE ***
# ---------------------------------------------------------------------------
_INPUT_DIR: Path = Path(r"S:\A_DATA\CompumedicsVideoTest_AP")
_SUBJECT_ID: str = "CompumedicsVideoTest_AP"
# output_dir is derived automatically: <project_root>/output/<subject_id>
# ---------------------------------------------------------------------------


@dataclass
class PsgCollectorConfig:
    """
    All parameters required to run a single-subject PSG video concatenation.

    Attributes
    ----------
    input_dir:
        Directory containing the segmented input files
        (e.g. CMVideo00001.avi, CMVideo00002.avi, …).
    output_dir:
        Directory for the output MP4 file and companion log.
        Defaults to <project_root>/output/<subject_id>.
        Created automatically if absent.
    subject_id:
        Human-readable identifier for the study/subject.
        Used as the output filename stem ({subject_id}.mp4) and
        logger name ({subject_id}.log).
    ffmpeg_path:
        Absolute path to the ffmpeg executable.
        Defaults to the bundled binary.
    ffprobe_path:
        Absolute path to the ffprobe executable.
        Defaults to the bundled binary.
    segment_glob:
        Glob pattern used to discover input segments inside input_dir.
    log_level:
        Logging level string (DEBUG, INFO, WARNING, ERROR).
    """

    input_dir: Path
    subject_id: str
    output_dir: Path = field(init=False)
    ffmpeg_path: Path = field(default_factory=lambda: _FFMPEG_BIN / "ffmpeg.exe")
    ffprobe_path: Path = field(default_factory=lambda: _FFMPEG_BIN / "ffprobe.exe")
    segment_glob: str = "*.avi"
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        """Derive output_dir from project root and subject_id."""
        self.output_dir = _OUTPUT_ROOT / self.subject_id


def get_config() -> "PsgCollectorConfig":
    """
    Return a PsgCollectorConfig built from the settings in this module.

    Edit _INPUT_DIR and _SUBJECT_ID above to change the active study.

    Returns
    -------
    PsgCollectorConfig
    """
    return PsgCollectorConfig(
        input_dir=_INPUT_DIR,
        subject_id=_SUBJECT_ID,
    )


def make_config(input_dir: Path, subject_id: str, **overrides) -> "PsgCollectorConfig":
    """
    Build a PsgCollectorConfig for a given study, used by batch_main.py.

    Parameters
    ----------
    input_dir:
        Directory of AVI segments for this subject.
    subject_id:
        Study identifier; also used as output filename stem and log name.
    **overrides:
        Optional field overrides: ffmpeg_path, ffprobe_path,
        segment_glob, log_level.

    Returns
    -------
    PsgCollectorConfig

    Raises
    ------
    TypeError
        If an unrecognised field name is supplied.
    """
    unknown = set(overrides) - {"ffmpeg_path", "ffprobe_path", "segment_glob", "log_level"}
    if unknown:
        raise TypeError(f"Unrecognised config fields: {unknown}")

    cfg = PsgCollectorConfig(input_dir=Path(input_dir), subject_id=str(subject_id))

    for key, value in overrides.items():
        setattr(cfg, key, value)

    return cfg
