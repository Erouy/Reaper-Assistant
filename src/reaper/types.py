"""The manifest type vocabulary: parsing type strings and checking values.

See docs/spec/soul-manifest.md#types. Values are JSON values (what travels on the
wire), so a ``datetime`` is a string here, not a Python ``datetime``.
"""

from __future__ import annotations

import datetime as dt
import difflib
import re
from dataclasses import dataclass
from typing import Any

SCALARS = ("string", "int", "float", "bool", "datetime", "object", "any", "null")

# YYYY-MM-DDTHH:MM[:SS[.ffffff]][Z|+HH:MM|-HH:MM]
_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})?$")


@dataclass(frozen=True)
class Type:
    """A parsed manifest type such as ``int`` or ``list[object]``."""

    name: str  # one of SCALARS, or "list"
    item: Type | None = None  # only for lists

    def __str__(self) -> str:
        return f"list[{self.item}]" if self.name == "list" else self.name


ANY = Type("any")


def parse_type(text: str) -> Type:
    """Parse a type string. Raises ``ValueError`` with a readable message."""
    if text in SCALARS:
        return Type(text)
    if text.startswith("list[") and text.endswith("]"):
        inner = text[len("list[") : -1]
        if not inner:
            raise ValueError("'list[]' needs an item type, e.g. 'list[string]'")
        return Type("list", parse_type(inner))
    if text == "list":
        raise ValueError("'list' needs an item type, e.g. 'list[string]' or 'list[any]'")
    if " " in text:
        raise ValueError(f"unknown type '{text}' (types contain no spaces)")
    hint = _type_hint(text)
    raise ValueError(f"unknown type '{text}'{hint}")


def _type_hint(text: str) -> str:
    aliases = {
        "str": "string",
        "integer": "int",
        "number": "float",
        "double": "float",
        "boolean": "bool",
        "dict": "object",
        "map": "object",
        "date": "datetime",
        "time": "datetime",
        "none": "null",
        "array": "list[any]",
    }
    lowered = text.lower()
    if lowered in aliases:
        return f" (did you mean '{aliases[lowered]}'?)"
    if lowered in SCALARS:
        return f" (did you mean '{lowered}'? types are lowercase)"
    close = difflib.get_close_matches(lowered, SCALARS, n=1)
    return f" (did you mean '{close[0]}'?)" if close else f" (known types: {', '.join(SCALARS)})"


def is_datetime(value: str) -> bool:
    """True if ``value`` is a datetime string as the spec defines it."""
    if not _DATETIME.match(value):
        return False
    try:
        dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False  # e.g. month 13
    return True


def check_value(t: Type, value: Any) -> str | None:
    """Check a JSON value against a type.

    Returns ``None`` if it matches, or a short description of the problem.
    """
    name = t.name
    if name == "any":
        return None
    if name == "null":
        return None if value is None else f"expected null, got {json_type(value)}"
    if name == "string":
        return None if isinstance(value, str) else f"expected a string, got {json_type(value)}"
    if name == "bool":
        return (
            None if isinstance(value, bool) else f"expected true or false, got {json_type(value)}"
        )
    if name == "int":
        if isinstance(value, int) and not isinstance(value, bool):
            return None
        return f"expected a whole number, got {json_type(value)}"
    if name == "float":
        if isinstance(value, int | float) and not isinstance(value, bool):
            return None
        return f"expected a number, got {json_type(value)}"
    if name == "object":
        return None if isinstance(value, dict) else f"expected an object, got {json_type(value)}"
    if name == "datetime":
        if not isinstance(value, str):
            return f"expected a datetime string, got {json_type(value)}"
        if is_datetime(value):
            return None
        return (
            f"'{value}' is not a datetime; use YYYY-MM-DDTHH:MM, "
            "optionally with seconds and an offset, e.g. 2026-11-08T14:30 or 2026-11-08T14:30Z"
        )
    if name == "list":
        if not isinstance(value, list):
            return f"expected a list, got {json_type(value)}"
        assert t.item is not None
        for i, item in enumerate(value):
            problem = check_value(t.item, item)
            if problem:
                return f"item {i}: {problem}"
        return None
    raise AssertionError(f"unhandled type {t}")


def json_type(value: Any) -> str:
    """Name a JSON value's type for error messages."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return "a whole number"
    if isinstance(value, float):
        return "a decimal number"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "an object"
    return type(value).__name__
