"""Command-line entry point for ``reaper``."""

import argparse
from collections.abc import Sequence

from reaper import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reaper",
        description="A modular, offline assistant built from Soul Blocks.",
    )
    parser.add_argument("--version", action="version", version=f"reaper {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
