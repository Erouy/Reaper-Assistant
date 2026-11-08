"""Reaper's home folder: where blocks, their data, config and logs live.

Layout (see docs/architecture.md#home-folder)::

    ~/.reaper/            override with the REAPER_HOME environment variable
      config.toml         user settings (created with everything commented out)
      crypt/<block>/      installed Soul Blocks (code only, read-only to the block)
      data/<block>/       each block's own data (given to it as REAPER_DATA_DIR)
      logs/reaper.log     rotating log file
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

HOME_ENV = "REAPER_HOME"

DEFAULT_CONFIG = """\
# Reaper settings.
# Everything here is commented out, so Reaper uses its defaults.
# Remove the "# " in front of a setting to change it.
# Docs: docs/architecture.md (Home folder) in the Reaper repo.

[log]
# How much goes into logs/reaper.log: "DEBUG", "INFO", "WARNING" or "ERROR".
# level = "INFO"

[calls]
# Seconds to wait for a block to answer a call, unless its manifest says otherwise.
# timeout = 30
"""


@dataclass(frozen=True)
class Home:
    """Paths inside a Reaper home folder."""

    root: Path

    @property
    def config_file(self) -> Path:
        return self.root / "config.toml"

    @property
    def crypt(self) -> Path:
        return self.root / "crypt"

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def log_file(self) -> Path:
        return self.logs / "reaper.log"

    def block_data_dir(self, block_name: str) -> Path:
        """The data folder for one block (not created here)."""
        return self.data / block_name


def home_path() -> Path:
    """Where the home folder is: ``$REAPER_HOME`` if set, else ``~/.reaper``."""
    override = os.environ.get(HOME_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".reaper"


def ensure_home(root: Path | None = None) -> Home:
    """Create the home folder layout if any part is missing, and return it.

    Safe to call on every run: existing folders and an existing config file are
    left untouched.
    """
    home = Home(root if root is not None else home_path())
    for folder in (home.root, home.crypt, home.data, home.logs):
        folder.mkdir(parents=True, exist_ok=True)
    if not home.config_file.exists():
        home.config_file.write_text(DEFAULT_CONFIG, encoding="utf-8")
    return home
