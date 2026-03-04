"""
Parallel multi-subject PSG video concatenation entrypoint.

Each subject is processed in its own OS process via ProcessPoolExecutor.
ProcessPoolExecutor is appropriate here because each worker spawns a
single ffmpeg subprocess (I/O-bound, not compute-bound Python), giving
true parallelism without GIL contention.

Configuration
-------------
Populate SUBJECTS with one PsgCollectorConfig per study directory.
Set MAX_WORKERS to the number of simultaneous ffmpeg processes allowed.
A value of 1 runs subjects sequentially (useful for debugging).

Output (per subject)
--------------------
- {output_dir}/{subject_id}.mp4
- {output_dir}/{subject_id}.log
- {output_dir}/concat_list.txt

Usage
-----
    python batch_main.py
"""

from __future__ import annotations

import logging
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from config.config import PsgCollectorConfig, make_config
from library.errors import ToolError
from library.logger import setup_logger
from library.reader.video_concat import VideoConcatenator

# ---------------------------------------------------------------------------
# *** CONFIGURE HERE ***
# Seed: N/A — no randomness in this pipeline.
# Parallel workers: explicitly set; document rationale above.
# ---------------------------------------------------------------------------
MAX_WORKERS: int = 4  # max simultaneous ffmpeg processes

SUBJECTS: list[PsgCollectorConfig] = [
    # Add one entry per subject.  Example:
    # make_config(
    #     input_dir=Path(r"S:\A_DATA\Subject001"),
    #     subject_id="Subject001",
    # ),
    # output_dir is derived automatically: <project_root>/output/<subject_id>
]
# ---------------------------------------------------------------------------


def _run_subject(
    config: PsgCollectorConfig,
) -> tuple[str, Path | None, str | None]:
    """
    Worker function executed in a child process.

    Each call sets up its own logger (writing to config.output_dir) so
    that log files are independent and do not collide between workers.

    Parameters
    ----------
    config:
        Configuration for a single subject.

    Returns
    -------
    tuple[str, Path | None, str | None]
        (subject_id, output_path_or_None, error_message_or_None)
    """
    logger = setup_logger(
        name=config.subject_id,
        output_dir=config.output_dir,
        level=config.log_level,
    )
    logger.info(
        "Worker started for subject: %s (pid implicit in process pool)",
        config.subject_id,
    )

    try:
        concatenator = VideoConcatenator(config, logger)
        output = concatenator.concatenate()
        logger.info("Worker finished: %s", output)
        return config.subject_id, output, None
    except ToolError as exc:
        logger.error("Worker failed: %s", exc)
        return config.subject_id, None, str(exc)


if __name__ == "__main__":
    if not SUBJECTS:
        print("No subjects configured in SUBJECTS list. Edit batch_main.py to add entries.")
        raise SystemExit(0)

    # Root logger for batch-level summary (stdout only; no file).
    root_logger = logging.getLogger("batch")
    root_logger.setLevel(logging.INFO)
    if not root_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
        )
        root_logger.addHandler(handler)

    root_logger.info(
        "Batch starting: %d subject(s), max_workers=%d",
        len(SUBJECTS),
        MAX_WORKERS,
    )

    results: list[tuple[str, Path | None, str | None]] = []

    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as pool:
        future_to_subject = {
            pool.submit(_run_subject, cfg): cfg.subject_id for cfg in SUBJECTS
        }
        for future in as_completed(future_to_subject):
            subject_id, output, error = future.result()
            results.append((subject_id, output, error))
            if error:
                root_logger.error("FAILED  %s — %s", subject_id, error)
            else:
                root_logger.info("SUCCESS %s → %s", subject_id, output)

    # Summary table
    n_ok = sum(1 for _, out, _ in results if out is not None)
    n_fail = len(results) - n_ok
    root_logger.info(
        "Batch complete: %d succeeded, %d failed (total %d)",
        n_ok, n_fail, len(results),
    )

    if n_fail > 0:
        raise SystemExit(1)
