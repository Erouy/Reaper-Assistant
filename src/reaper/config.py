"""Reaper settings, loaded in layers.

Each layer overrides the one before it::

    built-in defaults  ->  org layer (future, #62)  ->  user config.toml

Only the user layer exists today. The org layer will slot in between without
changing callers (docs/organizations.md, design rule 1).
"""

from __future__ import annotations

import difflib
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

DEFAULTS: dict[str, dict[str, Any]] = {
    "log": {"level": "INFO"},
    "calls": {"timeout": 30.0},
}


class ConfigError(Exception):
    """A config file is unreadable or contains a bad setting."""


@dataclass(frozen=True)
class Config:
    log_level: str
    call_timeout: float


def merge_layers(layers: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Merge config layers; later layers win, tables are merged key by key."""
    merged: dict[str, Any] = {}
    for layer in layers:
        for key, value in layer.items():
            if isinstance(value, Mapping) and isinstance(merged.get(key), dict):
                merged[key] = {**merged[key], **value}
            elif isinstance(value, Mapping):
                merged[key] = dict(value)
            else:
                merged[key] = value
    return merged


def read_layer(path: Path) -> dict[str, Any]:
    """Read one TOML layer. A missing file is an empty layer."""
    if not path.exists():
        return {}
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: not valid TOML: {e}") from e
    _check_keys(data, path)
    return data


def load_config(user_file: Path) -> Config:
    """Load settings: defaults, then the user's config.toml."""
    merged = merge_layers([DEFAULTS, read_layer(user_file)])
    return _to_config(merged, user_file)


def _check_keys(data: Mapping[str, Any], path: Path) -> None:
    for section, value in data.items():
        if section not in DEFAULTS:
            raise ConfigError(f"{path}: unknown section [{section}]{_hint(section, DEFAULTS)}")
        if not isinstance(value, Mapping):
            raise ConfigError(f"{path}: '{section}' must be a table, like [{section}]")
        for key in value:
            if key not in DEFAULTS[section]:
                hint = _hint(key, DEFAULTS[section])
                raise ConfigError(f"{path}: unknown setting '{section}.{key}'{hint}")


def _hint(word: str, choices: Mapping[str, Any]) -> str:
    close = difflib.get_close_matches(word, list(choices), n=1)
    return f" (did you mean '{close[0]}'?)" if close else ""


def _to_config(merged: Mapping[str, Any], path: Path) -> Config:
    level = merged["log"]["level"]
    if not isinstance(level, str) or level.upper() not in LOG_LEVELS:
        choices = ", ".join(LOG_LEVELS)
        raise ConfigError(f"{path}: log.level must be one of {choices}, got {level!r}")

    timeout = merged["calls"]["timeout"]
    if isinstance(timeout, bool) or not isinstance(timeout, int | float) or timeout <= 0:
        raise ConfigError(f"{path}: calls.timeout must be a number of seconds > 0, got {timeout!r}")

    return Config(log_level=level.upper(), call_timeout=float(timeout))
