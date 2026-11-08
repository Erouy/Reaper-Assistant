import re
from typing import Any

import pytest

from reaper.types import Type, check_value, is_datetime, parse_type


@pytest.mark.parametrize(
    "text", ["string", "int", "float", "bool", "datetime", "object", "any", "null"]
)
def test_scalars_parse(text: str) -> None:
    assert parse_type(text) == Type(text)
    assert str(parse_type(text)) == text


def test_nested_lists_parse() -> None:
    t = parse_type("list[list[int]]")
    assert t == Type("list", Type("list", Type("int")))
    assert str(t) == "list[list[int]]"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("str", "did you mean 'string'?"),
        ("String", "did you mean 'string'? types are lowercase"),
        ("integer", "did you mean 'int'?"),
        ("list", "'list' needs an item type"),
        ("list[]", "'list[]' needs an item type"),
        ("list[ int ]", "types contain no spaces"),
        ("list[strin]", "unknown type 'strin' (did you mean 'string'?)"),
        ("xyzzy", "known types:"),
    ],
)
def test_bad_types(text: str, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        parse_type(text)


@pytest.mark.parametrize(
    "value",
    [
        "2026-11-08T14:30",
        "2026-11-08T14:30:59",
        "2026-11-08T14:30:59.123456",
        "2026-11-08T14:30Z",
        "2026-11-08T14:30:00-08:00",
        "2026-11-08T14:30:00+05:30",
    ],
)
def test_datetimes_accepted(value: str) -> None:
    assert is_datetime(value)


@pytest.mark.parametrize(
    "value",
    ["2026-11-08", "14:30", "2026-13-08T14:30", "2026-11-08 14:30", "tomorrow", "2026-11-08T25:00"],
)
def test_datetimes_rejected(value: str) -> None:
    assert not is_datetime(value)


@pytest.mark.parametrize(
    ("type_text", "value"),
    [
        ("string", "hi"),
        ("int", 3),
        ("float", 3),
        ("float", 2.5),
        ("bool", False),
        ("datetime", "2026-11-08T10:00"),
        ("object", {"a": 1}),
        ("list[int]", [1, 2]),
        ("list[list[string]]", [["a"], []]),
        ("any", None),
        ("null", None),
    ],
)
def test_values_that_match(type_text: str, value: Any) -> None:
    assert check_value(parse_type(type_text), value) is None


@pytest.mark.parametrize(
    ("type_text", "value", "message"),
    [
        ("string", 3, "expected a string, got a whole number"),
        ("int", 3.0, "expected a whole number, got a decimal number"),
        ("int", True, "expected a whole number, got true"),
        ("float", "3", "expected a number, got a string"),
        ("bool", 1, "expected true or false, got a whole number"),
        ("datetime", "2026-11-08", "is not a datetime"),
        ("object", [], "expected an object, got a list"),
        ("list[int]", [1, "2"], "item 1: expected a whole number, got a string"),
        ("null", 0, "expected null"),
    ],
)
def test_values_that_dont_match(type_text: str, value: Any, message: str) -> None:
    problem = check_value(parse_type(type_text), value)
    assert problem is not None and message in problem
