"""Phase 1, end to end: the core drives both sample blocks (#15).

The clock (Python, with the SDK) and the calendar (JavaScript, no SDK) run side by
side under one BlockManager, and are used together the way a Tether will use
them in Phase 3. If a later refactor breaks Phase 1, this is the test that says so.
"""

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from reaper.home import ensure_home
from reaper.process import BlockEvent, BlockManager
from reaper.registry import Registry

BLOCKS = Path(__file__).parent.parent / "blocks"

# Locally, skip if Node isn't installed. In CI, Node is required: fail instead.
pytestmark = pytest.mark.skipif(
    shutil.which("node") is None and not os.environ.get("CI"), reason="Node.js is not installed"
)


def test_core_drives_both_sample_blocks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REAPER_BLOCK_PATH", str(BLOCKS))
    home = ensure_home()
    registry = Registry(home)
    assert registry.names == ["calendar", "clock"]

    events: list[BlockEvent] = []
    with BlockManager(home, on_event=events.append) as manager:
        clock = manager.start(registry.get("clock").manifest, registry.get("clock").folder)
        calendar = manager.start(registry.get("calendar").manifest, registry.get("calendar").folder)
        assert manager.names == ["clock", "calendar"]
        assert clock.running and calendar.running

        # Ask one block, act on the answer in the other: "add a reminder 10 minutes from now".
        now = dt.datetime.fromisoformat(manager.call("clock", "now")["time"])
        soon = (now + dt.timedelta(minutes=10)).isoformat(timespec="seconds")
        later = (now + dt.timedelta(hours=3)).isoformat(timespec="seconds")
        first = manager.call("calendar", "add_event", {"title": "Stand-up", "start": soon})
        manager.call("calendar", "add_event", {"title": "Dinner", "start": later})

        # Which events start within the next hour?
        hour = (now + dt.timedelta(hours=1)).isoformat(timespec="seconds")
        upcoming = manager.call(
            "calendar", "list_events", {"start": now.isoformat(timespec="seconds"), "end": hour}
        )
        assert [e["title"] for e in upcoming] == ["Stand-up"]
        assert dt.datetime.fromisoformat(upcoming[0]["start"]) == dt.datetime.fromisoformat(soon)

        # Both blocks keep working, in either order, and events arrived from the calendar.
        assert manager.call("clock", "timer", {"seconds": 0.1})["seconds"] == 0.1
        assert manager.call("calendar", "remove_event", {"id": first["id"]})["title"] == "Stand-up"
        assert [e.full_name for e in events] == ["calendar.event_added"] * 2

    # Both shut down cleanly: exit code 0, nothing left running.
    assert manager.names == []
    assert clock.returncode == 0
    assert calendar.returncode == 0
    stored = json.loads((home.data / "calendar" / "events.json").read_text(encoding="utf-8"))
    assert [e["title"] for e in stored["events"]] == ["Dinner"]


def test_phase_1_demo_through_the_real_cli(reaper_home: Path) -> None:
    """The exit demo, run as a separate `reaper` process exactly like a user would."""
    env = {**os.environ, "REAPER_HOME": str(reaper_home), "REAPER_BLOCK_PATH": str(BLOCKS)}

    def reaper(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "reaper", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=60,
        )

    added = reaper("call", "calendar", "add_event", "title=Exam 3", "start=2026-11-09T10:00")
    assert added.returncode == 0, added.stderr
    listed = reaper(
        "call", "calendar", "list_events", "start=2026-11-09T00:00", "end=2026-11-10T00:00"
    )
    assert listed.returncode == 0, listed.stderr
    assert json.loads(listed.stdout) == [json.loads(added.stdout)]
    now = reaper("call", "clock", "now")
    assert now.returncode == 0, now.stderr
    assert "time" in json.loads(now.stdout)
