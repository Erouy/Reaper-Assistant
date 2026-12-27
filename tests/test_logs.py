import logging
from pathlib import Path

import pytest

from reaper.logs import block_logger, log_block_line, setup_logging, shutdown_logging


def read_log(path: Path) -> str:
    shutdown_logging()  # flush and close before reading
    return path.read_text(encoding="utf-8")


def test_file_gets_info_but_terminal_only_warnings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log_file = tmp_path / "logs" / "reaper.log"
    setup_logging(log_file)
    logging.getLogger("reaper.test").info("hello file")
    logging.getLogger("reaper.test").warning("careful")
    logging.getLogger("reaper.test").debug("too detailed")

    text = read_log(log_file)
    assert "INFO    reaper.test: hello file" in text
    assert "careful" in text
    assert "too detailed" not in text
    assert capsys.readouterr().err == "WARNING reaper.test: careful\n"


def test_verbose_shows_debug_on_terminal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log_file = tmp_path / "reaper.log"
    setup_logging(log_file, verbose=True)
    logging.getLogger("reaper.test").debug("details")
    assert "DEBUG reaper.test: details" in capsys.readouterr().err
    assert "details" in read_log(log_file)


def test_setup_twice_does_not_duplicate(tmp_path: Path) -> None:
    log_file = tmp_path / "reaper.log"
    setup_logging(log_file)
    setup_logging(log_file)
    logging.getLogger("reaper.test").info("once")
    assert read_log(log_file).count("once") == 1


@pytest.mark.parametrize(
    ("line", "level", "message"),
    [
        ("INFO loaded 3 events", "INFO", "loaded 3 events"),
        ("WARNING disk almost full\r\n", "WARNING", "disk almost full"),
        ("ERROR could not open file", "ERROR", "could not open file"),
        ("DEBUG tick", "DEBUG", "tick"),
        ("just some text", "INFO", "just some text"),
        ("INFO", "INFO", "INFO"),
    ],
)
def test_block_stderr_levels(
    line: str, level: str, message: str, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        log_block_line(block_logger("clock"), line)
    [record] = caplog.records
    assert record.name == "reaper.block.clock"
    assert record.levelname == level
    assert record.getMessage() == message


def test_blank_block_lines_are_skipped(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        log_block_line(block_logger("clock"), "   \n")
    assert caplog.records == []
