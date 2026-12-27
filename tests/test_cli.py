from pathlib import Path

import pytest

from reaper import __version__
from reaper.cli import main


def test_version_flag_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"reaper {__version__}"


def test_no_args_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: reaper" in capsys.readouterr().out


def test_first_run_creates_home(reaper_home: Path) -> None:
    assert not reaper_home.exists()
    assert main([]) == 0
    for name in ("config.toml", "crypt", "data", "logs"):
        assert (reaper_home / name).exists()


def test_verbose_logs_home_folder(reaper_home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--verbose"]) == 0
    assert f"DEBUG reaper.cli: reaper {__version__}, home folder" in capsys.readouterr().err
    assert "home folder" in (reaper_home / "logs" / "reaper.log").read_text(encoding="utf-8")


def test_bad_config_is_an_error(reaper_home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    reaper_home.mkdir()
    (reaper_home / "config.toml").write_text("[log]\nlevel = 3\n", encoding="utf-8")
    assert main([]) == 1
    assert "reaper: error:" in capsys.readouterr().err
