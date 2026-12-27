from pathlib import Path

import pytest

from reaper.home import DEFAULT_CONFIG, ensure_home, home_path


def test_home_defaults_to_dot_reaper(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("REAPER_HOME")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert home_path() == tmp_path / ".reaper"


def test_reaper_home_env_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("REAPER_HOME", str(tmp_path / "elsewhere"))
    assert home_path() == (tmp_path / "elsewhere").resolve()


def test_ensure_home_creates_layout(reaper_home: Path) -> None:
    home = ensure_home()
    assert home.root == reaper_home.resolve()
    for folder in ("crypt", "data", "logs"):
        assert (reaper_home / folder).is_dir()
    assert (reaper_home / "config.toml").read_text(encoding="utf-8") == DEFAULT_CONFIG


def test_ensure_home_keeps_existing_config(reaper_home: Path) -> None:
    reaper_home.mkdir()
    (reaper_home / "config.toml").write_text('[log]\nlevel = "DEBUG"\n', encoding="utf-8")
    ensure_home()
    assert (reaper_home / "config.toml").read_text(encoding="utf-8") == '[log]\nlevel = "DEBUG"\n'


def test_block_data_dir_is_under_data(reaper_home: Path) -> None:
    home = ensure_home()
    assert home.block_data_dir("calendar") == home.data / "calendar"
