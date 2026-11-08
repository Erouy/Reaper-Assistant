"""Shared test setup."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from reaper.logs import shutdown_logging


@pytest.fixture(autouse=True)
def reaper_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Every test gets its own empty REAPER_HOME, so tests never touch ~/.reaper.

    REAPER_BLOCK_PATH is cleared too, so blocks from your own shell don't leak in.
    """
    home = tmp_path / "reaper-home"
    monkeypatch.setenv("REAPER_HOME", str(home))
    monkeypatch.delenv("REAPER_BLOCK_PATH", raising=False)
    yield home
    # Close log files, or Windows can't delete tmp_path afterwards.
    shutdown_logging()
