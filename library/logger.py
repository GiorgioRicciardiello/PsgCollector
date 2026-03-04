"""
Logging factory for PsgCollector.

Each call to setup_logger returns an independent Logger instance with
two handlers: console (stdout) and file ({output_dir}/{name}.log).
No module-level state is used; the caller owns the returned logger.
"""

import logging
from pathlib import Path


def setup_logger(name: str, output_dir: Path, level: str = "INFO") -> logging.Logger:
    """
    Configure and return a named logger with console and file handlers.

    Parameters
    ----------
    name:
        Logger name, also used as the log filename stem.
    output_dir:
        Directory in which to write {name}.log.  Created if absent.
    level:
        Logging level string accepted by logging.getLevelName
        (e.g. "DEBUG", "INFO", "WARNING").

    Returns
    -------
    logging.Logger
        Configured logger instance.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    numeric_level = logging.getLevelName(level.upper())
    if not isinstance(numeric_level, int):
        raise ValueError(f"Invalid log level: {level!r}")

    logger = logging.getLogger(name)
    logger.setLevel(numeric_level)

    # Guard against duplicate handlers when called more than once
    # (e.g. in batch workers that re-import the module).
    if logger.handlers:
        return logger

    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(numeric_level)
    stream_handler.setFormatter(fmt)

    log_path = output_dir / f"{name}.log"
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(fmt)

    logger.addHandler(stream_handler)
    logger.addHandler(file_handler)

    return logger
