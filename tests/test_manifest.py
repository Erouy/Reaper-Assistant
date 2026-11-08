import datetime as dt
import re
from pathlib import Path

import pytest

from reaper.manifest import ManifestError, load_manifest, main, parse_manifest
from reaper.types import Type

FIXTURES = Path(__file__).parent / "fixtures" / "manifests"
SPEC = Path(__file__).parent.parent / "docs" / "spec" / "soul-manifest.md"

GOOD = sorted((FIXTURES / "good").glob("*.toml"))
BAD = sorted((FIXTURES / "bad").glob("*.toml"))


def expectations(path: Path) -> list[str]:
    """Each bad fixture lists the messages it must produce as '# expect: ...' lines."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [line.removeprefix("# expect: ") for line in lines if line.startswith("# expect: ")]


@pytest.mark.parametrize("path", GOOD, ids=lambda p: p.stem)
def test_good_fixtures_load(path: Path) -> None:
    manifest = load_manifest(path)
    assert manifest.spec == "0"
    assert manifest.warnings == ()


@pytest.mark.parametrize("path", BAD, ids=lambda p: p.stem)
def test_bad_fixtures_are_rejected(path: Path) -> None:
    expected = expectations(path)
    assert expected, f"{path.name} has no '# expect:' lines"
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    message = str(exc.value)
    for part in expected:
        assert part in message


def test_spec_examples_are_valid() -> None:
    """Every full manifest in the spec document must pass the loader."""
    text = SPEC.read_text(encoding="utf-8")
    examples = [b for b in re.findall(r"```toml\n(.*?)```", text, re.S) if b.startswith("spec")]
    assert len(examples) == 2  # calendar and clock
    for example in examples:
        parse_manifest(example, "soul-manifest.md example")


def test_calendar_fields_parse_into_models() -> None:
    m = load_manifest(FIXTURES / "good" / "calendar.toml")
    assert m.name == "calendar"
    assert m.command == ("node", "main.js")
    assert m.permissions.filesystem == ("data",)
    assert m.permissions.network is False
    assert list(m.actions) == ["add_event", "list_events", "remove_event"]

    add = m.actions["add_event"]
    assert add.returns == Type("object")
    assert add.params["title"].type == Type("string")
    assert add.params["title"].description.startswith("Short name")
    assert add.params["end"].optional is True
    assert add.params["start"].optional is False

    listing = m.actions["list_events"]
    assert listing.returns == Type("list", Type("object"))
    assert listing.params["start"].type == Type("datetime")

    assert m.events["event_added"].payload["id"].type == Type("string")


def test_everything_fixture_covers_every_key() -> None:
    m = load_manifest(FIXTURES / "good" / "everything.toml")
    assert m.kind == "wrapped"
    assert m.install == ("{python}", "adapter/setup.py")
    assert m.permissions.exec is True
    assert m.provenance.made_by == "reaper"
    assert m.provenance.created == dt.date(2026, 11, 8)
    assert m.license == "MIT"
    start = m.actions["start_session"]
    assert start.timeout == 5.0
    assert start.params["minutes"].optional is True
    assert start.params["targets"].type == Type("list", Type("string"))
    assert m.actions["reset"].returns == Type("null")
    assert str(m.events["session_finished"].payload["hits"].type) == "list[list[int]]"
    assert "scores" in m.actions and "scores" in m.events


def test_defaults() -> None:
    m = load_manifest(FIXTURES / "good" / "clock.toml")
    assert m.kind == "native"
    assert m.permissions.filesystem == ()
    assert m.permissions.network is False and m.permissions.exec is False
    assert m.provenance.made_by == "human"
    assert m.install is None
    assert m.actions["now"].params == {}
    assert m.actions["now"].timeout is None


def test_block_with_nothing_to_do_warns() -> None:
    text = (FIXTURES / "good" / "clock.toml").read_text(encoding="utf-8")
    text = text[: text.index("[[actions]]")]
    m = parse_manifest(text)
    assert m.warnings == (
        "the block has no [[actions]] and no [[events]], so it can't do anything",
    )


def test_folder_path_finds_soul_toml(tmp_path: Path) -> None:
    (tmp_path / "soul.toml").write_bytes((FIXTURES / "good" / "clock.toml").read_bytes())
    assert load_manifest(tmp_path).name == "clock"


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ManifestError, match="soul.toml: file not found"):
        load_manifest(tmp_path)


def test_not_utf8(tmp_path: Path) -> None:
    (tmp_path / "soul.toml").write_bytes('spec = "0"\n# caf\xe9\n'.encode("latin-1"))
    with pytest.raises(ManifestError, match="not UTF-8 text"):
        load_manifest(tmp_path)


def test_utf8_bom_is_accepted(tmp_path: Path) -> None:
    text = (FIXTURES / "good" / "clock.toml").read_text(encoding="utf-8")
    (tmp_path / "soul.toml").write_text(text, encoding="utf-8-sig")
    assert load_manifest(tmp_path).name == "clock"


def test_error_lists_every_problem() -> None:
    with pytest.raises(ManifestError) as exc:
        load_manifest(FIXTURES / "bad" / "many_problems.toml")
    assert len(exc.value.problems) == 4
    first_line = str(exc.value).splitlines()[0]
    assert first_line.endswith("many_problems.toml: 4 problems")


def test_windows_flags_in_args_are_not_paths() -> None:
    text = (FIXTURES / "good" / "clock.toml").read_text(encoding="utf-8")
    text = text.replace('["{python}", "main.py"]', '["bin/tool", "/v", "--out=x"]')
    assert parse_manifest(text).command == ("bin/tool", "/v", "--out=x")


def test_check_command_ok_and_errors(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURES / "good" / "clock.toml")]) == 0
    assert "ok (clock 0.1.0)" in capsys.readouterr().out
    assert main([str(FIXTURES / "bad" / "bad_version.toml")]) == 1
    assert "is not MAJOR.MINOR.PATCH" in capsys.readouterr().out
    assert main([]) == 2
