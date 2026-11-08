"""Command-line entry point for ``reaper``.

Commands:

    reaper list                              installed blocks and whether they're usable
    reaper info <block>                      a block's actions, events and permissions
    reaper call <block> <action> key=value   run one action and print the result

Exit codes: 0 success, 1 the block or action failed, 2 bad usage (unknown block,
bad params, ...).
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from reaper import __version__
from reaper.config import Config, ConfigError, load_config
from reaper.home import Home, ensure_home
from reaper.logs import setup_logging, shutdown_logging
from reaper.manifest import Field, Manifest, ManifestError, load_manifest
from reaper.process import (
    ActionError,
    BlockError,
    BlockProcess,
    CallTimeout,
    ParamsError,
    UnknownAction,
)
from reaper.registry import BLOCK_PATH_ENV, BlockEntry, Registry, UnknownBlock
from reaper.types import Type

log = logging.getLogger("reaper.cli")

OK, FAILED, USAGE = 0, 1, 2

# Plain-word aliases for the themed commands (D15). They work, but are hidden from
# --help so the docs stay themed. argparse's own `aliases=` would show them, so
# instead the alias is swapped for the real command name before parsing. Add an
# entry when its command exists: "install": "harvest" (#17), "uninstall": "release"
# (#18), "start": "wake" and "stop": "rest" (#28).
HIDDEN_ALIASES: dict[str, str] = {}


class CliError(Exception):
    """An error to print as ``reaper: error: ...`` with an exit code."""

    def __init__(self, message: str, code: int = FAILED) -> None:
        super().__init__(message)
        self.code = code


# --- Parsing ---------------------------------------------------------------------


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
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    commands.add_parser(
        "list",
        help="list installed Soul Blocks",
        description=f"List the Soul Blocks Reaper can see: the Crypt, then {BLOCK_PATH_ENV}.",
    )

    info = commands.add_parser(
        "info",
        help="show a block's actions, events and permissions",
        description="Show what a block can do. <block> is a name, or a path to a block folder.",
    )
    info.add_argument("block", help="block name (see 'reaper list'), or a block folder")

    call = commands.add_parser(
        "call",
        help="run one action of a block",
        description=(
            "Run one action and print its result as JSON. Params are key=value pairs; "
            "values are converted to the types in the block's manifest. Use JSON for "
            'lists and objects, e.g. tags=\'["a", "b"]\'.'
        ),
        epilog="example: reaper call calendar add_event title='Exam 3' start=2026-11-09T10:00",
    )
    call.add_argument("block", help="block name, or a block folder")
    call.add_argument("action", help="action name (see 'reaper info <block>')")
    call.add_argument("params", nargs="*", metavar="key=value", help="the action's params")
    call.add_argument(
        "--timeout", type=float, metavar="SECONDS", help="how long to wait for an answer"
    )
    return parser


def resolve_aliases(argv: list[str]) -> list[str]:
    """Swap a hidden alias for its real command (only in the command position)."""
    for i, arg in enumerate(argv):
        if arg.startswith("-"):
            continue  # a global option such as -v
        if arg in HIDDEN_ALIASES:
            return [*argv[:i], HIDDEN_ALIASES[arg], *argv[i + 1 :]]
        break
    return argv


# --- Main ------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(resolve_aliases(list(sys.argv[1:] if argv is None else argv)))

    try:
        home = ensure_home()
        config = load_config(home.config_file)
    except (OSError, ConfigError) as e:
        print(f"reaper: error: {e}", file=sys.stderr)
        return FAILED

    setup_logging(home.log_file, level=config.log_level, verbose=args.verbose)
    try:
        log.debug("reaper %s, home folder %s", __version__, home.root)
        if args.command is None:
            parser.print_help()
            return OK
        handler = {"list": cmd_list, "info": cmd_info, "call": cmd_call}[args.command]
        return handler(args, home, config)
    except CliError as e:
        print(f"reaper: error: {e}", file=sys.stderr)
        return e.code
    finally:
        shutdown_logging()


def find_block(name_or_path: str, home: Home) -> BlockEntry:
    """A block by name, or by folder path (anything with a / or \\, or '.')."""
    if any(sep in name_or_path for sep in ("/", "\\")) or name_or_path in (".", ".."):
        folder = Path(name_or_path).resolve()
        try:
            manifest = load_manifest(folder)
        except ManifestError as e:
            raise CliError(str(e)) from None
        return BlockEntry(manifest.name, folder, "path", manifest=manifest)
    try:
        entry = Registry(home).get(name_or_path)
    except UnknownBlock as e:
        raise CliError(str(e), USAGE) from None
    if not entry.ok:
        raise CliError(f"block '{entry.name}' can't be used:\n{entry.error}")
    return entry


# --- reaper list -----------------------------------------------------------------


def cmd_list(args: argparse.Namespace, home: Home, config: Config) -> int:
    registry = Registry(home)
    if not registry.entries:
        print("No Soul Blocks found.")
        print(f"  Looked in the Crypt: {home.crypt}")
        if registry.extra_dirs:
            for folder in registry.extra_dirs:
                print(f"  and in {BLOCK_PATH_ENV}: {folder}")
        else:
            print(f"  To try the sample blocks, set {BLOCK_PATH_ENV} to the repo's blocks folder.")
        return OK

    width = shutil.get_terminal_size((100, 24)).columns
    rows = []
    for entry in registry.entries:
        if entry.ok:
            assert entry.manifest is not None
            rows.append((entry.name, entry.manifest.version, "ok", entry.manifest.description))
        else:
            reason = (entry.error or "").splitlines()[0]
            status = "duplicate" if reason.startswith("duplicate") else "broken"
            hint = reason if status == "duplicate" else f"run 'reaper info {entry.folder}'"
            rows.append((entry.name, "-", status, hint))
    headers = ("NAME", "VERSION", "STATUS", "DESCRIPTION")
    widths = [max(len(r[i]) for r in [headers, *rows]) for i in range(3)]
    for row in [headers, *rows]:
        line = "  ".join(cell.ljust(w) for cell, w in zip(row[:3], widths, strict=True))
        line = f"{line}  {row[3]}"
        print(line if len(line) <= width else line[: width - 3] + "...")
    return OK


# --- reaper info -----------------------------------------------------------------


def cmd_info(args: argparse.Namespace, home: Home, config: Config) -> int:
    entry = find_block(args.block, home)
    assert entry.manifest is not None
    print(describe(entry.manifest, entry.folder))
    return OK


def describe(m: Manifest, folder: Path) -> str:
    lines = [f"{m.name} {m.version} ({m.kind})", m.description, ""]
    lines.append(f"Folder:   {folder}")
    lines.append(f"Run:      {' '.join(m.command)}")
    if m.authors:
        lines.append(f"Authors:  {', '.join(m.authors)}")
    if m.license:
        lines.append(f"License:  {m.license}")
    if m.homepage:
        lines.append(f"Homepage: {m.homepage}")
    if m.provenance.made_by != "human" or m.provenance.source:
        made = m.provenance.made_by
        if m.provenance.generator:
            made += f" ({m.provenance.generator})"
        lines.append(f"Made by:  {made}")
        if m.provenance.source:
            lines.append(f"Source:   {m.provenance.source}")

    p = m.permissions
    filesystem = ", ".join("data (its own data folder)" if s == "data" else s for s in p.filesystem)
    lines += [
        "",
        "Permissions (declared; not enforced until sandboxing, #21):",
        f"  filesystem  {filesystem or 'none beyond its own folder'}",
        f"  network     {'yes' if p.network else 'no'}",
        f"  exec        {'yes' if p.exec else 'no'}",
    ]

    lines += ["", "Actions:"] if m.actions else ["", "Actions: none"]
    for action in m.actions.values():
        signature = ", ".join(_field_sig(f) for f in action.params.values())
        lines.append(f"  {action.name}({signature}) -> {action.returns}")
        lines.append(f"      {action.description}")
        for f in action.params.values():
            if f.description:
                lines.append(f"      {f.name}: {f.description}")
        if action.timeout:
            lines.append(f"      (waits up to {action.timeout:g} s)")

    lines += ["", "Events:"] if m.events else ["", "Events: none"]
    for event in m.events.values():
        payload = ", ".join(_field_sig(f) for f in event.payload.values())
        lines.append(f"  {m.name}.{event.name} {{{payload}}}")
        lines.append(f"      {event.description}")

    for warning in m.warnings:
        lines += ["", f"Warning: {warning}"]
    return "\n".join(lines)


def _field_sig(f: Field) -> str:
    return f"{f.name}{'?' if f.optional else ''}: {f.type}"


# --- reaper call -----------------------------------------------------------------


def cmd_call(args: argparse.Namespace, home: Home, config: Config) -> int:
    entry = find_block(args.block, home)
    manifest = entry.manifest
    assert manifest is not None
    action = manifest.actions.get(args.action)
    if action is None:
        known = ", ".join(manifest.actions) or "none"
        raise CliError(
            f"block '{manifest.name}' has no action '{args.action}' (actions: {known})", USAGE
        )
    try:
        params = parse_params(args.params, action.params)
    except ParamsError as e:
        raise CliError(_params_message(manifest.name, args.action, e.problems), USAGE) from None

    block = BlockProcess(
        manifest,
        entry.folder,
        home.block_data_dir(manifest.name),
        default_timeout=config.call_timeout,
    )
    try:
        block.start()
        result = block.call(args.action, params, timeout=args.timeout)
    except ParamsError as e:
        raise CliError(_params_message(manifest.name, args.action, e.problems), USAGE) from None
    except UnknownAction as e:
        raise CliError(str(e), USAGE) from None
    except ActionError as e:
        message = f"{manifest.name}.{args.action} failed: {e.message}"
        if e.code not in (1000,):
            message += f" (error {e.code})"
        raise CliError(message) from None
    except CallTimeout:
        waited = args.timeout or action.timeout or config.call_timeout
        raise CliError(
            f"{manifest.name}.{args.action} did not answer within {waited:g} s. "
            "Use --timeout SECONDS to wait longer."
        ) from None
    except BlockError as e:
        raise CliError(str(e)) from None
    finally:
        block.stop()

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return OK


def parse_params(pairs: list[str], fields: dict[str, Field]) -> dict[str, Any]:
    """Turn ``key=value`` arguments into params, using the manifest's types.

    Raises :class:`ParamsError` listing every problem.
    """
    params: dict[str, Any] = {}
    problems = []
    for pair in pairs:
        key, sep, text = pair.partition("=")
        if not sep or not key:
            problems.append(f"expected key=value, got '{pair}'")
            continue
        if key in params:
            problems.append(f"'{key}' is given twice")
            continue
        f = fields.get(key)
        # Unknown keys are passed as text; the manifest check then names them.
        try:
            params[key] = convert(text, f.type) if f else text
        except ValueError as e:
            problems.append(f"'{key}': {e}")
    if problems:
        raise ParamsError("bad params", problems)
    return params


def convert(text: str, t: Type) -> Any:
    """Convert one command-line value to a manifest type. Raises ValueError."""
    if t.name in ("string", "datetime"):
        return text  # datetimes are checked against the spec by the process manager
    if t.name == "int":
        try:
            return int(text)
        except ValueError:
            raise ValueError(f"expected a whole number, got '{text}'") from None
    if t.name == "float":
        try:
            return float(text)
        except ValueError:
            raise ValueError(f"expected a number, got '{text}'") from None
    if t.name == "bool":
        lowered = text.lower()
        if lowered in ("true", "yes", "1"):
            return True
        if lowered in ("false", "no", "0"):
            return False
        raise ValueError(f"expected true or false, got '{text}'")
    if t.name == "null":
        if text == "null":
            return None
        raise ValueError(f"expected null, got '{text}'")
    # object, list[...] and any: JSON. For 'any', plain text is fine too.
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if t.name == "any":
            return text
        example = '{"key": "value"}' if t.name == "object" else '["a", "b"]'
        raise ValueError(f"expected JSON for {t}, e.g. '{example}', got '{text}'") from None


def _params_message(block: str, action: str, problems: list[str]) -> str:
    lines = [f"bad params for {block}.{action}:", *(f"  - {p}" for p in problems)]
    lines.append(f"Run 'reaper info {block}' to see its params.")
    return "\n".join(lines)


if __name__ == "__main__":
    raise SystemExit(main())
