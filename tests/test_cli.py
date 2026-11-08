import json
import os
import re
import shutil
from pathlib import Path

import pytest

from reaper import __version__, cli
from reaper.cli import main
from reaper.types import parse_type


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


# --- list / info / call (#11) ------------------------------------------------------

REPO = Path(__file__).parent.parent
BLOCKS = REPO / "blocks"
needs_node = pytest.mark.skipif(
    shutil.which("node") is None and not os.environ.get("CI"), reason="Node.js is not installed"
)


@pytest.fixture
def sample_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REAPER_BLOCK_PATH", str(BLOCKS))


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_list_shows_sample_blocks(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "list")
    assert code == 0
    lines = out.splitlines()
    assert lines[0].split() == ["NAME", "VERSION", "STATUS", "DESCRIPTION"]
    assert lines[1].startswith("calendar  0.1.0    ok      Stores events")
    assert lines[2].startswith("clock     0.1.0    ok      Tells the time")


def test_list_when_empty(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("REAPER_BLOCK_PATH", raising=False)
    code, out, _ = run(capsys, "list")
    assert code == 0
    assert out.startswith("No Soul Blocks found.")
    assert "set REAPER_BLOCK_PATH" in out


def test_list_shows_broken_blocks(reaper_home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main([])  # create the home folder
    (reaper_home / "crypt" / "broken").mkdir()
    (reaper_home / "crypt" / "broken" / "soul.toml").write_text("spec = 0\n", encoding="utf-8")
    capsys.readouterr()
    code, out, _ = run(capsys, "list")
    assert code == 0
    assert "broken  -        broken  run 'reaper info " in out


def test_info_describes_a_block(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "info", "calendar")
    assert code == 0
    assert out.startswith(
        "calendar 0.1.0 (native)\nStores events and answers questions about them."
    )
    assert "Run:      node main.js" in out
    assert "filesystem  data (its own data folder)" in out
    assert "add_event(title: string, start: datetime, end?: datetime) -> object" in out
    assert "      title: Short name of the event, e.g. 'Exam 3'." in out
    assert "calendar.event_added {id: string, title: string, start: datetime}" in out


def test_info_accepts_a_folder_and_shows_problems(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "info", str(BLOCKS / "clock"))
    assert code == 0
    assert "timer(seconds: float) -> object" in out
    assert "(waits up to 3610 s)" in out
    code, _, err = run(capsys, "info", str(REPO / "tests" / "no-such-block"))
    assert code == 1
    assert "file not found" in err


def test_unknown_block(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "call", "clok", "now")
    assert code == 2
    assert err == (
        "reaper: error: no Soul Block named 'clok' (did you mean 'clock'?). "
        "Run 'reaper list' to see them.\n"
    )


def test_call_clock_now(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "call", "clock", "now")
    assert code == 0
    assert set(json.loads(out)) == {"time", "timezone", "weekday"}


def test_call_converts_params(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "call", "clock", "timer", "seconds=0.1")
    assert code == 0
    assert json.loads(out)["seconds"] == 0.1


def test_call_bad_params(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "call", "clock", "timer", "seconds=abc", "oops")
    assert code == 2
    assert err.splitlines() == [
        "reaper: error: bad params for clock.timer:",
        "  - 'seconds': expected a number, got 'abc'",
        "  - expected key=value, got 'oops'",
        "Run 'reaper info clock' to see its params.",
    ]
    code, _, err = run(capsys, "call", "clock", "timer")
    assert code == 2
    assert "  - missing param 'seconds' (float)" in err


def test_call_action_error(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "call", "clock", "timer", "seconds=5000")
    assert code == 1
    assert err == (
        "reaper: error: clock.timer failed: seconds must be between 0 and 3600, got 5000.\n"
    )


def test_call_unknown_action(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "call", "clock", "nope")
    assert code == 2
    assert "block 'clock' has no action 'nope' (actions: now, timer)" in err


def test_call_timeout(sample_blocks: None, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "call", "clock", "timer", "seconds=3", "--timeout", "0.3")
    assert code == 1
    assert "clock.timer did not answer within 0.3 s. Use --timeout SECONDS" in err


@needs_node
def test_call_calendar_add_then_list(
    sample_blocks: None, reaper_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = run(
        capsys, "call", "calendar", "add_event", "title=Exam 3", "start=2026-11-09T10:00"
    )
    assert code == 0
    added = json.loads(out)
    code, out, _ = run(
        capsys, "call", "calendar", "list_events", "start=2026-11-09T00:00", "end=2026-11-10T00:00"
    )
    assert code == 0
    assert json.loads(out) == [added]
    assert (reaper_home / "data" / "calendar" / "events.json").is_file()


def test_hidden_aliases(
    monkeypatch: pytest.MonkeyPatch, sample_blocks: None, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(cli.HIDDEN_ALIASES, "ls", "list")
    assert cli.resolve_aliases(["-v", "ls"]) == ["-v", "list"]
    assert cli.resolve_aliases(["call", "ls"]) == ["call", "ls"]  # only the command position
    code, out, _ = run(capsys, "ls")
    assert code == 0 and out.startswith("NAME")
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "ls" not in capsys.readouterr().out.split()  # hidden from help


@pytest.mark.parametrize(
    ("text", "type_text", "value"),
    [
        ("hi", "string", "hi"),
        ("3", "int", 3),
        ("2.5", "float", 2.5),
        ("yes", "bool", True),
        ("False", "bool", False),
        ('{"a": 1}', "object", {"a": 1}),
        ('["a", "b"]', "list[string]", ["a", "b"]),
        ("plain words", "any", "plain words"),
        ("[1]", "any", [1]),
        ("2026-11-09T10:00", "datetime", "2026-11-09T10:00"),
    ],
)
def test_convert(text: str, type_text: str, value: object) -> None:
    assert cli.convert(text, parse_type(type_text)) == value


@pytest.mark.parametrize(
    ("text", "type_text", "message"),
    [
        ("3.5", "int", "expected a whole number"),
        ("maybe", "bool", "expected true or false"),
        ("a,b", "list[string]", "expected JSON for list[string]"),
    ],
)
def test_convert_errors(text: str, type_text: str, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        cli.convert(text, parse_type(type_text))
