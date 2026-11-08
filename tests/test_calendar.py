"""The calendar sample block (blocks/calendar), written in plain JavaScript."""

import json
import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from reaper.manifest import load_manifest
from reaper.process import ActionError, BlockEvent, BlockProcess, ParamsError

CALENDAR = Path(__file__).parent.parent / "blocks" / "calendar"
NODE = shutil.which("node")

# Locally, skip if Node isn't installed. In CI, Node is required: fail instead.
pytestmark = pytest.mark.skipif(
    NODE is None and not os.environ.get("CI"), reason="Node.js is not installed"
)


@pytest.fixture
def events() -> list[BlockEvent]:
    return []


@pytest.fixture
def calendar(tmp_path: Path, events: list[BlockEvent]) -> Iterator[BlockProcess]:
    block = BlockProcess(
        load_manifest(CALENDAR), CALENDAR, tmp_path / "data", on_event=events.append
    )
    with block:
        yield block


def test_manifest_is_valid() -> None:
    manifest = load_manifest(CALENDAR)
    assert list(manifest.actions) == ["add_event", "list_events", "remove_event"]
    assert manifest.permissions.filesystem == ("data",)


def test_add_then_list_returns_it(calendar: BlockProcess) -> None:
    added = calendar.call("add_event", {"title": "Exam 3", "start": "2026-11-09T10:00"})
    assert added["title"] == "Exam 3"
    assert added["start"].startswith("2026-11-09T10:00:00")  # local time, now with an offset
    assert added["start"][19] in "+-"
    assert added["end"] is None
    listed = calendar.call("list_events", {"start": "2026-11-09T00:00", "end": "2026-11-10T00:00"})
    assert listed == [added]


def test_add_emits_event_added(calendar: BlockProcess, events: list[BlockEvent]) -> None:
    added = calendar.call("add_event", {"title": "Gym", "start": "2026-11-09T07:00"})
    payload = {"id": added["id"], "title": "Gym", "start": added["start"]}
    assert events == [BlockEvent("calendar", "event_added", payload)]


def test_list_is_sorted_and_filtered(calendar: BlockProcess) -> None:
    for title, start in [
        ("late", "2026-11-09T18:00"),
        ("early", "2026-11-09T08:00"),
        ("next day", "2026-11-10T08:00"),
        ("day before", "2026-11-08T23:59"),
    ]:
        calendar.call("add_event", {"title": title, "start": start})
    listed = calendar.call("list_events", {"start": "2026-11-09T00:00", "end": "2026-11-10T00:00"})
    assert [e["title"] for e in listed] == ["early", "late"]


def test_offsets_are_compared_as_instants(calendar: BlockProcess) -> None:
    added = calendar.call("add_event", {"title": "call", "start": "2026-11-09T12:00Z"})
    listed = calendar.call(
        "list_events", {"start": "2026-11-09T11:59:00Z", "end": "2026-11-09T12:01:00Z"}
    )
    assert listed == [added]


def test_end_and_remove(calendar: BlockProcess) -> None:
    added = calendar.call(
        "add_event", {"title": "Lab", "start": "2026-11-09T13:00", "end": "2026-11-09T15:00"}
    )
    assert added["end"].startswith("2026-11-09T15:00:00")
    assert calendar.call("remove_event", {"id": added["id"]}) == added
    assert (
        calendar.call("list_events", {"start": "2026-11-09T00:00", "end": "2026-11-10T00:00"}) == []
    )


def test_remove_unknown_id(calendar: BlockProcess) -> None:
    with pytest.raises(ActionError) as exc:
        calendar.call("remove_event", {"id": "nope"})
    assert (exc.value.code, exc.value.message, exc.value.data) == (
        1000,
        "No event with id 'nope'.",
        {"id": "nope"},
    )


def test_end_before_start(calendar: BlockProcess) -> None:
    with pytest.raises(ActionError, match="end must not be before start"):
        calendar.call(
            "add_event", {"title": "x", "start": "2026-11-09T10:00", "end": "2026-11-09T09:00"}
        )


def test_bad_datetime_is_caught_by_reaper_first(calendar: BlockProcess) -> None:
    with pytest.raises(ParamsError, match="'start': '2026-11-09' is not a datetime"):
        calendar.call("add_event", {"title": "x", "start": "2026-11-09"})


def test_events_persist_in_the_data_folder(tmp_path: Path) -> None:
    manifest = load_manifest(CALENDAR)
    with BlockProcess(manifest, CALENDAR, tmp_path / "data") as first:
        added = first.call("add_event", {"title": "Exam 3", "start": "2026-11-09T10:00"})
    stored = json.loads((tmp_path / "data" / "events.json").read_text(encoding="utf-8"))
    assert stored == {"version": 1, "events": [added]}
    with BlockProcess(manifest, CALENDAR, tmp_path / "data") as second:
        listed = second.call(
            "list_events", {"start": "2026-11-09T00:00", "end": "2026-11-10T00:00"}
        )
    assert listed == [added]
    assert not (CALENDAR / "data").exists()  # nothing written into the block folder


def test_raw_protocol_edge_cases(tmp_path: Path) -> None:
    """Checks the block's own validation, which Reaper's checks normally hide."""
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "list_events", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"spec": "9"}},
        {"jsonrpc": "2.0", "id": 3, "method": "initialize", "params": {"spec": "0"}},
        {"jsonrpc": "2.0", "id": 4, "method": "nope", "params": {}},
        {"jsonrpc": "2.0", "id": 5, "method": "add_event", "params": {"title": "x"}},
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "add_event",
            "params": {"title": "x", "start": "2026-02-31T10:00"},
        },
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "list_events",
            "params": {"start": 5, "end": "x", "z": 1},
        },
        "not json",
        {"jsonrpc": "2.0", "id": 8, "method": "shutdown", "params": {}},
    ]
    text = "\n".join(line if isinstance(line, str) else json.dumps(line) for line in lines) + "\n"
    done = subprocess.run(
        [NODE or "node", "main.js"],
        cwd=CALENDAR,
        input=text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "REAPER_DATA_DIR": str(tmp_path / "data")},
        timeout=30,
    )
    replies = {m.get("id"): m for m in map(json.loads, done.stdout.splitlines())}
    assert replies[1]["error"]["code"] == 1001
    assert replies[2]["error"] == {
        "code": 1002,
        "message": "this block speaks spec '0'",
        "data": {"supported": ["0"]},
    }
    assert replies[3]["result"]["actions"] == ["add_event", "list_events", "remove_event"]
    assert replies[4]["error"]["code"] == -32601
    assert replies[5]["error"] == {"code": -32602, "message": "missing param 'start'."}
    assert replies[6]["error"]["message"] == "start is not a real date and time: 2026-02-31T10:00."
    assert replies[7]["error"]["message"] == "unknown param 'z' (params: start, end)."
    assert replies[None]["error"]["code"] == -32700
    assert replies[8]["result"] is None
    assert done.returncode == 0
