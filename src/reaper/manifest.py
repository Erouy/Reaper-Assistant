"""Load and validate ``soul.toml`` manifests (docs/spec/soul-manifest.md).

``load_manifest(path)`` returns a :class:`Manifest` or raises
:class:`ManifestError` listing **every** problem found, not just the first, each
with where it is and, when possible, how to fix it.

Check a manifest by hand::

    python -m reaper.manifest path/to/block-folder-or-soul.toml
"""

from __future__ import annotations

import datetime as dt
import difflib
import re
import sys
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from reaper.types import ANY, Type, parse_type

MANIFEST_FILE = "soul.toml"
SUPPORTED_SPECS = ("0",)
PLACEHOLDERS = ("{python}",)
RESERVED_NAMES = ("initialize", "shutdown", "event")
FILESYSTEM_SCOPES = ("data",)
KINDS = ("native", "wrapped")
MADE_BY = ("human", "reaper")
BLOCK_NAME_MAX = 32
NAME_MAX = 64

NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")
_PLACEHOLDER_RE = re.compile(r"^\{[A-Za-z_]+\}$")

TOP_KEYS = ("spec", "block", "run", "permissions", "provenance", "actions", "events")
BLOCK_KEYS = ("name", "version", "description", "authors", "license", "homepage")
RUN_KEYS = ("command", "install", "kind")
PERMISSION_KEYS = ("filesystem", "network", "exec")
PROVENANCE_KEYS = ("made_by", "source", "generator", "created")
ACTION_KEYS = ("name", "description", "params", "returns", "timeout")
EVENT_KEYS = ("name", "description", "payload")
FIELD_KEYS = ("type", "description", "optional")


# --- The parsed manifest ---------------------------------------------------------


@dataclass(frozen=True)
class Field:
    """One parameter of an action, or one key of an event payload."""

    name: str
    type: Type
    description: str = ""
    optional: bool = False


@dataclass(frozen=True)
class Action:
    name: str
    description: str
    params: dict[str, Field] = field(default_factory=dict)
    returns: Type = ANY
    timeout: float | None = None


@dataclass(frozen=True)
class Event:
    name: str
    description: str
    payload: dict[str, Field] = field(default_factory=dict)


@dataclass(frozen=True)
class Permissions:
    filesystem: tuple[str, ...] = ()
    network: bool = False
    exec: bool = False


@dataclass(frozen=True)
class Provenance:
    made_by: str = "human"
    source: str | None = None
    generator: str | None = None
    created: dt.date | None = None  # a date or a datetime


@dataclass(frozen=True)
class Manifest:
    spec: str
    name: str
    version: str
    description: str
    command: tuple[str, ...]
    authors: tuple[str, ...] = ()
    license: str | None = None
    homepage: str | None = None
    install: tuple[str, ...] | None = None
    kind: str = "native"
    permissions: Permissions = Permissions()
    provenance: Provenance = Provenance()
    actions: dict[str, Action] = field(default_factory=dict)
    events: dict[str, Event] = field(default_factory=dict)
    # Things that are allowed but probably a mistake, e.g. a block with no actions.
    warnings: tuple[str, ...] = ()


# --- Errors ----------------------------------------------------------------------


@dataclass(frozen=True)
class Problem:
    where: str  # e.g. "actions.list_events.params.start"; "" for the whole file
    message: str

    def __str__(self) -> str:
        return f"{self.where}: {self.message}" if self.where else self.message


class ManifestError(Exception):
    """A manifest could not be read, or is invalid. ``problems`` lists every issue."""

    def __init__(self, source: str, problems: Sequence[Problem]) -> None:
        self.source = source
        self.problems = list(problems)
        super().__init__(str(self))

    def __str__(self) -> str:
        if len(self.problems) == 1:
            return f"{self.source}: {self.problems[0]}"
        lines = [f"{self.source}: {len(self.problems)} problems"]
        lines += [f"  - {p}" for p in self.problems]
        return "\n".join(lines)


# --- Loading ---------------------------------------------------------------------


def manifest_path(path: str | Path) -> Path:
    """Accept a block folder or a ``soul.toml`` path; return the file's path."""
    path = Path(path)
    return path / MANIFEST_FILE if path.is_dir() else path


def load_manifest(path: str | Path) -> Manifest:
    """Read and validate a manifest from a block folder or a ``soul.toml`` file."""
    file = manifest_path(path)
    source = str(file)
    try:
        raw = file.read_bytes()
    except FileNotFoundError:
        raise ManifestError(source, [Problem("", "file not found")]) from None
    except OSError as e:
        raise ManifestError(source, [Problem("", f"can't read it: {e.strerror}")]) from None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ManifestError(source, [Problem("", "not UTF-8 text")]) from None
    return parse_manifest(text, source)


def parse_manifest(text: str, source: str = MANIFEST_FILE) -> Manifest:
    """Validate manifest TOML text. ``source`` names it in error messages."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ManifestError(source, [Problem("", f"not valid TOML: {e}")]) from None
    return _Checker(source).manifest(data)


# --- Validation ------------------------------------------------------------------


class _Checker:
    """Walks the parsed TOML, collecting every problem instead of stopping at one."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.problems: list[Problem] = []

    def problem(self, where: str, message: str) -> None:
        self.problems.append(Problem(where, message))

    # The whole file.

    def manifest(self, data: dict[str, Any]) -> Manifest:
        self.keys(data, TOP_KEYS, "")

        spec = data.get("spec")
        if spec is None:
            self.problem("spec", f'missing; add spec = "{SUPPORTED_SPECS[-1]}" at the top')
        elif not isinstance(spec, str):
            self.problem("spec", f'must be a string in quotes, e.g. spec = "{spec}"')
        elif spec not in SUPPORTED_SPECS:
            supported = ", ".join(f'"{s}"' for s in SUPPORTED_SPECS)
            self.problem("spec", f'unsupported version "{spec}"; this Reaper supports {supported}')

        block = self.table(data, "block", required=True)
        run = self.table(data, "run", required=True)
        self.keys(block, BLOCK_KEYS, "block")
        name = self.string(block, "block", "name", required=True)
        if name is not None:
            self.name(name, "block.name", BLOCK_NAME_MAX)
        version = self.string(block, "block", "version", required=True)
        if version is not None and not VERSION_RE.match(version):
            self.problem(
                "block.version",
                f"'{version}' is not MAJOR.MINOR.PATCH, e.g. '0.1.0' or '1.2.0-beta'",
            )
        description = self.string(block, "block", "description", required=True, nonempty=True)
        authors = self.string_list(block, "block", "authors")
        license_ = self.string(block, "block", "license")
        homepage = self.string(block, "block", "homepage")

        self.keys(run, RUN_KEYS, "run")
        command = self.command(run, "command", required=True)
        install = self.command(run, "install", required=False)
        kind = self.string(run, "run", "kind")
        if kind is not None and kind not in KINDS:
            self.problem("run.kind", f"must be {_or(KINDS)}, got '{kind}'")

        # Checked in the order they usually appear in the file, so problems are too.
        permissions = self.permissions(self.table(data, "permissions"))
        provenance = self.provenance(self.table(data, "provenance"))
        actions = self.actions(data.get("actions"))
        events = self.events(data.get("events"))

        if self.problems:
            raise ManifestError(self.source, self.problems)

        warnings = []
        if not actions and not events:
            warnings.append(
                "the block has no [[actions]] and no [[events]], so it can't do anything"
            )
        return Manifest(
            spec=spec,
            name=name,
            version=version,
            description=description,
            command=command,
            authors=authors,
            license=license_,
            homepage=homepage,
            install=install,
            kind=kind or "native",
            permissions=permissions,
            provenance=provenance,
            actions=actions,
            events=events,
            warnings=tuple(warnings),
        )

    # Sections.

    def permissions(self, table: dict[str, Any]) -> Permissions:
        self.keys(table, PERMISSION_KEYS, "permissions")
        scopes = self.string_list(table, "permissions", "filesystem")
        for scope in scopes:
            if scope not in FILESYSTEM_SCOPES:
                hint = " (paths outside the block are not supported yet; see #19)"
                self.problem(
                    "permissions.filesystem",
                    f"unknown scope '{scope}'; v0 knows {_or(FILESYSTEM_SCOPES)}{hint}",
                )
        return Permissions(
            filesystem=scopes,
            network=self.boolean(table, "permissions", "network"),
            exec=self.boolean(table, "permissions", "exec"),
        )

    def provenance(self, table: dict[str, Any]) -> Provenance:
        self.keys(table, PROVENANCE_KEYS, "provenance")
        made_by = self.string(table, "provenance", "made_by")
        if made_by is not None and made_by not in MADE_BY:
            self.problem("provenance.made_by", f"must be {_or(MADE_BY)}, got '{made_by}'")
        created = table.get("created")
        if created is not None and not isinstance(created, dt.date | dt.datetime):
            fix = f"created = {created}" if isinstance(created, str) else "created = 2026-11-08"
            self.problem("provenance.created", f"must be a TOML date without quotes, e.g. {fix}")
            created = None
        return Provenance(
            made_by=made_by or "human",
            source=self.string(table, "provenance", "source"),
            generator=self.string(table, "provenance", "generator"),
            created=created,
        )

    def actions(self, value: Any) -> dict[str, Action]:
        actions: dict[str, Action] = {}
        for where, entry in self.entries(value, "actions"):
            self.keys(entry, ACTION_KEYS, where)
            name = self.entry_name(entry, where, actions, "action")
            description = self.string(entry, where, "description", required=True, nonempty=True)
            params = self.fields(entry.get("params"), f"{where}.params")
            returns = ANY
            if "returns" in entry:
                returns = self.type_of(entry["returns"], f"{where}.returns", allow_optional=False)
            timeout = entry.get("timeout")
            if timeout is not None and (
                isinstance(timeout, bool) or not isinstance(timeout, int | float) or timeout <= 0
            ):
                self.problem(
                    f"{where}.timeout", f"must be a number of seconds > 0, got {timeout!r}"
                )
                timeout = None
            if name is not None and description is not None and returns is not None:
                actions[name] = Action(
                    name=name,
                    description=description,
                    params=params,
                    returns=returns,
                    timeout=float(timeout) if timeout is not None else None,
                )
        return actions

    def events(self, value: Any) -> dict[str, Event]:
        events: dict[str, Event] = {}
        for where, entry in self.entries(value, "events"):
            self.keys(entry, EVENT_KEYS, where)
            name = self.entry_name(entry, where, events, "event")
            description = self.string(entry, where, "description", required=True, nonempty=True)
            payload = self.fields(entry.get("payload"), f"{where}.payload")
            if name is not None and description is not None:
                events[name] = Event(name=name, description=description, payload=payload)
        return events

    def entries(self, value: Any, section: str) -> list[tuple[str, dict[str, Any]]]:
        """The tables of an ``[[actions]]`` / ``[[events]]`` array, with locations."""
        if value is None:
            return []
        if not isinstance(value, list):
            self.problem(section, f"must be written as [[{section}]] tables")
            return []
        result = []
        for i, entry in enumerate(value, start=1):
            if not isinstance(entry, dict):
                self.problem(f"{section}[{i}]", f"must be written as a [[{section}]] table")
                continue
            # Locate by name when it's a usable one, else by position (1 = first).
            name = entry.get("name")
            where = (
                f"{section}.{name}"
                if isinstance(name, str) and NAME_RE.match(name)
                else (f"{section}[{i}]")
            )
            result.append((where, entry))
        return result

    def entry_name(
        self, entry: dict[str, Any], where: str, seen: Mapping[str, Any], what: str
    ) -> str | None:
        name = self.string(entry, where, "name", required=True)
        if name is None:
            return None
        if not self.name(name, f"{where}.name", NAME_MAX):
            return None
        if what == "action" and name in RESERVED_NAMES:
            self.problem(
                f"{where}.name", f"'{name}' is reserved by the protocol; pick another name"
            )
            return None
        if name in seen:
            self.problem(f"{where}.name", f"there is already an {what} called '{name}'")
            return None
        return name

    def fields(self, value: Any, where: str) -> dict[str, Field]:
        """``params`` or ``payload``: a table mapping field names to field specs."""
        if value is None:
            return {}
        if not isinstance(value, dict):
            self.problem(where, 'must be a table, e.g. { start = "datetime" }')
            return {}
        fields: dict[str, Field] = {}
        for name, spec in value.items():
            here = f"{where}.{name}"
            if not self.name(name, here, NAME_MAX, what="field name"):
                continue
            if isinstance(spec, str):  # short form: "datetime" or "datetime?"
                optional = spec.endswith("?")
                t = self.type_of(spec, here, allow_optional=True)
                if t is not None:
                    fields[name] = Field(name=name, type=t, optional=optional)
            elif isinstance(spec, dict):  # long form: { type = ..., description = ... }
                self.keys(spec, FIELD_KEYS, here)
                type_text = spec.get("type")
                if type_text is None:
                    self.problem(here, 'missing type, e.g. type = "string"')
                    continue
                if isinstance(type_text, str) and type_text.endswith("?"):
                    self.problem(
                        f"{here}.type",
                        f'write type = "{type_text[:-1]}" and optional = true '
                        "(the ? shortcut is only for the short form)",
                    )
                    continue
                t = self.type_of(type_text, f"{here}.type", allow_optional=False)
                description = self.string(spec, here, "description") or ""
                optional = self.boolean(spec, here, "optional")
                if t is not None:
                    fields[name] = Field(name, t, description, optional)
            else:
                self.problem(here, 'must be a type like "string", or a table with a type key')
        return fields

    def type_of(self, value: Any, where: str, *, allow_optional: bool) -> Type | None:
        if not isinstance(value, str):
            self.problem(where, f'must be a type string like "string", got {_toml_type(value)}')
            return None
        text = value
        if text.endswith("?"):
            if not allow_optional:
                self.problem(where, "'?' (optional) only makes sense for params and payload fields")
                return None
            text = text[:-1]
        try:
            return parse_type(text)
        except ValueError as e:
            self.problem(where, str(e))
            return None

    def command(self, run: dict[str, Any], key: str, *, required: bool) -> tuple[str, ...] | None:
        where = f"run.{key}"
        value = run.get(key)
        if value is None:
            if required:
                self.problem(where, 'missing, e.g. command = ["node", "main.js"]')
            return None
        if isinstance(value, str):
            suggestion = ", ".join(f'"{part}"' for part in value.split())
            self.problem(where, f"must be a list, not a string: {key} = [{suggestion}]")
            return None
        if not isinstance(value, list) or not value:
            self.problem(where, 'must be a non-empty list of strings, e.g. ["node", "main.js"]')
            return None
        if not all(isinstance(part, str) and part for part in value):
            self.problem(where, "every item must be a non-empty string")
            return None

        for i, part in enumerate(value):
            here = f"{where}[{i}]"
            if _PLACEHOLDER_RE.match(part):
                if part not in PLACEHOLDERS:
                    self.problem(here, f"unknown placeholder '{part}'; known: {_or(PLACEHOLDERS)}")
            elif any(p in part for p in PLACEHOLDERS):
                self.problem(here, f"a placeholder must be a whole item, got '{part}'")
            elif problem := _path_problem(part, is_program=(i == 0)):
                self.problem(here, problem)
        return tuple(value)

    # Single values.

    def keys(self, table: Mapping[str, Any], known: Sequence[str], where: str) -> None:
        for key in table:
            if key not in known:
                close = difflib.get_close_matches(key, known, n=1)
                hint = f" (did you mean '{close[0]}'?)" if close else ""
                place = f"{where}.{key}" if where else key
                self.problem(place, f"unknown key{hint}")

    def table(self, data: Mapping[str, Any], key: str, *, required: bool = False) -> dict[str, Any]:
        value = data.get(key)
        if value is None:
            if required:
                self.problem(f"[{key}]", "missing section")
            return {}
        if not isinstance(value, dict):
            self.problem(key, f"must be a [{key}] table")
            return {}
        return value

    def string(
        self,
        table: Mapping[str, Any],
        where: str,
        key: str,
        *,
        required: bool = False,
        nonempty: bool = False,
    ) -> str | None:
        place = f"{where}.{key}"
        value = table.get(key)
        if value is None:
            if required:
                self.problem(place, "missing")
            return None
        if not isinstance(value, str):
            self.problem(place, f"must be a string, got {_toml_type(value)}")
            return None
        if nonempty and not value.strip():
            self.problem(place, "must not be empty")
            return None
        return value

    def string_list(self, table: Mapping[str, Any], where: str, key: str) -> tuple[str, ...]:
        value = table.get(key)
        if value is None:
            return ()
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            self.problem(f"{where}.{key}", f'must be a list of strings, e.g. {key} = ["..."]')
            return ()
        return tuple(value)

    def boolean(self, table: Mapping[str, Any], where: str, key: str) -> bool:
        value = table.get(key, False)
        if not isinstance(value, bool):
            self.problem(f"{where}.{key}", f"must be true or false, got {_toml_type(value)}")
            return False
        return value

    def name(self, name: str, where: str, max_len: int, what: str = "name") -> bool:
        if not NAME_RE.match(name):
            suggestion = _suggest_name(name)
            hint = f"; try '{suggestion}'" if suggestion else ""
            self.problem(
                where,
                f"'{name}' is not a valid {what}: use lowercase letters, digits and _, "
                f"starting with a letter{hint}",
            )
            return False
        if len(name) > max_len:
            self.problem(where, f"'{name}' is longer than {max_len} characters")
            return False
        return True


# --- Helpers ---------------------------------------------------------------------


def _path_problem(part: str, *, is_program: bool) -> str | None:
    """Check one command item against the portability rules (spec, rules 2 and 3)."""
    win = PureWindowsPath(part)
    if win.drive or part.startswith("~"):
        return f"'{part}' is an absolute path; blocks must work on any machine"
    if is_program and PurePosixPath(part).is_absolute():
        return f"'{part}' is an absolute path; blocks must work on any machine"
    if is_program and "\\" in part:
        return f"use / as the path separator: '{part.replace(chr(92), '/')}'"
    segments = re.split(r"[\\/]", part)
    if ".." in segments:
        return f"'{part}' points outside the block folder ('..' is not allowed)"
    return None


def _suggest_name(name: str) -> str | None:
    """Turn 'listEvents' or 'aim-trainer' into 'list_events' / 'aim_trainer'."""
    s = re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).lower()
    s = re.sub(r"[^a-z0-9_]+", "_", s).strip("_")
    return s if s and NAME_RE.match(s) and s != name else None


def _or(choices: Sequence[str]) -> str:
    quoted = [f"'{c}'" for c in choices]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " or " + quoted[-1]


def _toml_type(value: Any) -> str:
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, int):
        return "an integer"
    if isinstance(value, float):
        return "a float"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "an array"
    if isinstance(value, dict):
        return "a table"
    if isinstance(value, dt.date | dt.datetime | dt.time):
        return "a date/time"
    return type(value).__name__


# --- python -m reaper.manifest ---------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    """Check manifests by hand: ``python -m reaper.manifest <folder-or-file>...``."""
    paths = list(sys.argv[1:] if argv is None else argv)
    if not paths:
        print("usage: python -m reaper.manifest <block-folder-or-soul.toml>...", file=sys.stderr)
        return 2
    ok = True
    for path in paths:
        try:
            manifest = load_manifest(path)
        except ManifestError as e:
            print(e)
            ok = False
            continue
        print(f"{manifest_path(path)}: ok ({manifest.name} {manifest.version})")
        for warning in manifest.warnings:
            print(f"  warning: {warning}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
