import os
import shutil
from pathlib import Path

import pytest

from reaper.home import ensure_home
from reaper.registry import Registry, UnknownBlock, block_path_dirs

REPO = Path(__file__).parent.parent
BLOCKS = REPO / "blocks"
GOOD = REPO / "tests" / "fixtures" / "manifests" / "good"


def make_block(folder: Path, manifest: Path) -> Path:
    folder.mkdir(parents=True)
    shutil.copy(manifest, folder / "soul.toml")
    return folder


def test_finds_the_sample_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REAPER_BLOCK_PATH", str(BLOCKS))
    registry = Registry(ensure_home())
    assert registry.names == ["calendar", "clock"]
    assert registry.get("clock").folder == BLOCKS / "clock"
    assert registry.get("clock").source == "REAPER_BLOCK_PATH"


def test_block_path_entries_can_be_block_folders(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("REAPER_BLOCK_PATH", os.pathsep.join([str(BLOCKS / "clock"), "", "  "]))
    assert block_path_dirs() == [BLOCKS / "clock"]
    assert Registry(ensure_home()).names == ["clock"]


def test_crypt_comes_first_and_duplicates_are_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    home = ensure_home()
    make_block(home.crypt / "clock", GOOD / "clock.toml")
    monkeypatch.setenv("REAPER_BLOCK_PATH", str(BLOCKS))
    registry = Registry(home)
    assert registry.get("clock").folder == home.crypt / "clock"
    duplicate = [e for e in registry.entries if e.folder == BLOCKS / "clock"][0]
    assert not duplicate.ok
    assert duplicate.error is not None and duplicate.error.startswith("duplicate:")


def test_broken_blocks_are_listed_not_hidden(tmp_path: Path) -> None:
    home = ensure_home()
    broken = home.crypt / "broken"
    broken.mkdir()
    (broken / "soul.toml").write_text('spec = "0"\n', encoding="utf-8")
    entry = Registry(home).get("broken")
    assert not entry.ok
    assert entry.error is not None and "[block]: missing section" in entry.error


def test_unknown_block_suggests_a_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REAPER_BLOCK_PATH", str(BLOCKS))
    with pytest.raises(
        UnknownBlock, match="no Soul Block named 'clok' \\(did you mean 'clock'\\?\\)"
    ):
        Registry(ensure_home()).get("clok")


def test_folders_without_soul_toml_are_ignored(tmp_path: Path) -> None:
    home = ensure_home()
    (home.crypt / "not-a-block").mkdir()
    (home.crypt / "notes.txt").write_text("hi", encoding="utf-8")
    assert Registry(home).entries == []
