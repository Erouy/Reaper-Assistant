"""The clock sample block (blocks/clock)."""

import datetime as dt
import importlib.util
import time
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from reaper.manifest import load_manifest
from reaper.process import ActionError, BlockProcess, ParamsError

CLOCK = Path(__file__).parent.parent / "blocks" / "clock"


@pytest.fixture(scope="module")
def clock(tmp_path_factory: pytest.TempPathFactory) -> Iterator[BlockProcess]:
    data = tmp_path_factory.mktemp("clock-data")
    with BlockProcess(load_manifest(CLOCK), CLOCK, data) as block:
        yield block


@pytest.fixture(scope="module")
def clock_module() -> ModuleType:
    """blocks/clock/main.py imported as a module (its run() only starts under __main__).

    Imported once: the SDK refuses to register the same action twice.
    """
    spec = importlib.util.spec_from_file_location("clock_main", CLOCK / "main.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manifest_is_valid() -> None:
    manifest = load_manifest(CLOCK)
    assert list(manifest.actions) == ["now", "timer"]
    assert list(manifest.events) == ["minute"]
    assert manifest.permissions.filesystem == ()


def test_handshake(clock: BlockProcess) -> None:
    assert clock.running


def test_now_is_the_local_time(clock: BlockProcess) -> None:
    result = clock.call("now")
    reported = dt.datetime.fromisoformat(result["time"])
    assert reported.tzinfo is not None  # always with an offset
    assert abs((dt.datetime.now().astimezone() - reported).total_seconds()) < 5
    assert result["weekday"] == reported.strftime("%A")
    assert result["timezone"]


def test_timer_waits(clock: BlockProcess) -> None:
    started = time.monotonic()
    result = clock.call("timer", {"seconds": 0.5})
    assert time.monotonic() - started >= 0.5
    assert result["seconds"] == 0.5
    assert dt.datetime.fromisoformat(result["finished"]) >= dt.datetime.fromisoformat(
        result["started"]
    )


@pytest.mark.parametrize("seconds", [-1, 3601])
def test_timer_rejects_out_of_range(clock: BlockProcess, seconds: float) -> None:
    with pytest.raises(ActionError, match="seconds must be between 0 and 3600"):
        clock.call("timer", {"seconds": seconds})


def test_timer_needs_a_number(clock: BlockProcess) -> None:
    with pytest.raises(ParamsError, match="'seconds': expected a number"):
        clock.call("timer", {"seconds": "ten"})


def test_next_minute(clock_module: ModuleType) -> None:
    tz = dt.timezone(dt.timedelta(hours=-8))
    moment = dt.datetime(2026, 11, 8, 23, 59, 30, 500, tzinfo=tz)
    assert clock_module.next_minute(moment) == dt.datetime(2026, 11, 9, 0, 0, tzinfo=tz)


def test_minute_event_fires_at_the_minute(
    clock_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Runs the ticker against a fake clock: no real minute of waiting."""
    tz = dt.UTC
    fake_now = [dt.datetime(2026, 11, 8, 14, 2, 58, tzinfo=tz)]
    emitted: list[tuple[str, dict]] = []
    monkeypatch.setattr(clock_module, "local_now", lambda: fake_now[0])
    # A stand-in for the time module, only inside the clock: sleeping moves the fake clock.
    fake_time = SimpleNamespace(
        sleep=lambda s: fake_now.__setitem__(0, fake_now[0] + dt.timedelta(seconds=s))
    )
    monkeypatch.setattr(clock_module, "time", fake_time)
    monkeypatch.setattr(clock_module, "emit", lambda name, payload: emitted.append((name, payload)))

    last = clock_module.wait_for_next_minute(None)
    last = clock_module.wait_for_next_minute(last)
    assert emitted == [
        ("minute", {"time": "2026-11-08T14:03:00+00:00"}),
        ("minute", {"time": "2026-11-08T14:04:00+00:00"}),
    ]
    # Never the same minute twice, even if asked again within that minute.
    assert clock_module.wait_for_next_minute(dt.datetime(2026, 11, 8, 14, 5, tzinfo=tz)) == (
        dt.datetime(2026, 11, 8, 14, 5, tzinfo=tz)
    )
    assert len(emitted) == 2
