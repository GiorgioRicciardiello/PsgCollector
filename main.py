"""
Single-subject PSG video concatenation entrypoint.

Study configuration lives in config/config.py (_INPUT_DIR, _SUBJECT_ID).
Edit that file to change the active study, then run:

    python main.py

Output (written to <project_root>/output/<subject_id>/)
-------------------------------------------------------
- {subject_id}.avi        — concatenated full-night video
- {subject_id}.log        — timestamped run log
- concat_list.txt         — ffmpeg concat manifest (audit trail)
"""

from config.config import get_config
from library.errors import ToolError
from library.logger import setup_logger
from library.reader.video_concat import VideoConcatenator

if __name__ == "__main__":
    config = get_config()

    logger = setup_logger(
        name=config.subject_id,
        output_dir=config.output_dir,
        level=config.log_level,
    )

    logger.info("Starting PSG video concatenation for subject: %s", config.subject_id)
    logger.info("Input directory : %s", config.input_dir)
    logger.info("Output directory: %s", config.output_dir)

    try:
        concatenator = VideoConcatenator(config, logger)
        output = concatenator.concatenate()
        logger.info("Finished successfully. Output: %s", output)
    except ToolError as exc:
        logger.error("Concatenation failed: %s", exc)
        raise SystemExit(1) from exc
