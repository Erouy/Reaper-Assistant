from pathlib import Path

import pytest

from reaper.config import ConfigError, load_config, merge_layers
from reaper.home import DEFAULT_CONFIG


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_defaults_when_file_missing(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")
    assert config.log_level == "INFO"
    assert config.call_timeout == 30.0


def test_default_config_file_changes_nothing(tmp_path: Path) -> None:
    assert load_config(write(tmp_path, DEFAULT_CONFIG)) == load_config(tmp_path / "missing.toml")


def test_user_file_overrides_defaults(tmp_path: Path) -> None:
    config = load_config(write(tmp_path, '[log]\nlevel = "debug"\n[calls]\ntimeout = 5\n'))
    assert config.log_level == "DEBUG"
    assert config.call_timeout == 5.0


def test_layers_merge_table_by_table() -> None:
    merged = merge_layers([{"a": {"x": 1, "y": 2}}, {"a": {"y": 3}}, {"b": {"z": 4}}])
    assert merged == {"a": {"x": 1, "y": 3}, "b": {"z": 4}}


def test_invalid_toml_names_the_file(tmp_path: Path) -> None:
    path = write(tmp_path, "[log\n")
    with pytest.raises(ConfigError, match="config.toml: not valid TOML"):
        load_config(path)


def test_unknown_setting_suggests_a_fix(tmp_path: Path) -> None:
    with pytest.raises(
        ConfigError, match=r"unknown setting 'log\.levle' \(did you mean 'level'\?\)"
    ):
        load_config(write(tmp_path, '[log]\nlevle = "DEBUG"\n'))


def test_unknown_section(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=r"unknown section \[call\] \(did you mean 'calls'\?\)"):
        load_config(write(tmp_path, "[call]\ntimeout = 5\n"))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ('[log]\nlevel = "LOUD"\n', "log.level must be one of"),
        ("[calls]\ntimeout = 0\n", "calls.timeout must be a number of seconds > 0"),
        ('[calls]\ntimeout = "30"\n', "calls.timeout must be a number of seconds > 0"),
        ("[calls]\ntimeout = true\n", "calls.timeout must be a number of seconds > 0"),
    ],
)
def test_bad_values(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_config(write(tmp_path, text))
