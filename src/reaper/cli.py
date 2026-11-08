"""Command-line entry point for ``reaper``."""

import argparse
import logging
import sys
from collections.abc import Sequence

from reaper import __version__
from reaper.config import ConfigError, load_config
from reaper.home import ensure_home
from reaper.logs import setup_logging, shutdown_logging

log = logging.getLogger("reaper.cli")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reaper",
        description="A modular, offline assistant built from Soul Blocks.",
    )
    parser.add_argument("--version", action="version", version=f"reaper {__version__}")
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="show detailed logs on the terminal (they always go to the log file)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        home = ensure_home()
        config = load_config(home.config_file)
    except (OSError, ConfigError) as e:
        print(f"reaper: error: {e}", file=sys.stderr)
        return 1

    setup_logging(home.log_file, level=config.log_level, verbose=args.verbose)
    try:
        log.debug("reaper %s, home folder %s", __version__, home.root)
        parser.print_help()
        return 0
    finally:
        shutdown_logging()


if __name__ == "__main__":
    raise SystemExit(main())
