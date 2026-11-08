"""Logging: a rotating file in ~/.reaper/logs/, plus warnings (or everything, with
``--verbose``) on the terminal.

Everything Reaper logs goes through the ``reaper`` logger. Each block's stderr is
logged by ``reaper.block.<name>`` (see :func:`log_block_line`).
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGGER_NAME = "reaper"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 3

FILE_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
CONSOLE_FORMAT = "%(levelname)s %(name)s: %(message)s"

# Marks the handlers this module installs, so setting up again replaces them
# instead of stacking duplicates (and tests can tidy up after themselves).
_OURS = "_reaper_handler"

_BLOCK_LEVELS = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "WARN": logging.WARNING,
    "ERROR": logging.ERROR,
}


def setup_logging(log_file: Path, *, level: str = "INFO", verbose: bool = False) -> None:
    """Send Reaper's logs to ``log_file`` (rotating) and to stderr.

    ``level`` controls the file. The terminal shows warnings and errors only,
    unless ``verbose`` is set, in which case it shows everything (DEBUG and up)
    and the file does too.
    """
    shutdown_logging()
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    log_file.parent.mkdir(parents=True, exist_ok=True)
    # delay=True: don't open (and lock, on Windows) the file until the first record.
    file_handler = RotatingFileHandler(
        log_file, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8", delay=True
    )
    file_handler.setLevel(logging.DEBUG if verbose else level)
    file_handler.setFormatter(logging.Formatter(FILE_FORMAT))

    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.DEBUG if verbose else logging.WARNING)
    console.setFormatter(logging.Formatter(CONSOLE_FORMAT))

    for handler in (file_handler, console):
        setattr(handler, _OURS, True)
        logger.addHandler(handler)


def shutdown_logging() -> None:
    """Undo :func:`setup_logging`: remove and close its handlers."""
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        if getattr(handler, _OURS, False):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(logging.NOTSET)
    logger.propagate = True


def block_logger(block_name: str) -> logging.Logger:
    """The logger that a block's stderr is written to."""
    return logging.getLogger(f"{LOGGER_NAME}.block.{block_name}")


def log_block_line(logger: logging.Logger, line: str) -> None:
    """Log one line of a block's stderr.

    A line may start with a level and a space (``WARNING disk almost full``);
    it is then logged at that level, without the prefix. Anything else is INFO.
    See docs/spec/protocol.md#transport.
    """
    line = line.rstrip("\r\n")
    if not line.strip():
        return
    first, _, rest = line.partition(" ")
    level = _BLOCK_LEVELS.get(first)
    if level is not None and rest:
        logger.log(level, rest)
    else:
        logger.info(line)
