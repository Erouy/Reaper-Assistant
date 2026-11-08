import dataclasses
import logging
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from reaper.home import ensure_home
from reaper.manifest import Manifest, load_manifest
from reaper.process import (
    ActionError,
    BlockCrashed,
    BlockError,
    BlockEvent,
    BlockManager,
    BlockProcess,
    BlockStartError,
    CallTimeout,
    ParamsError,
    ProtocolViolation,
    UnknownAction,
    resolve_command,
)

FAKE = Path(__file__).parent / "fixtures" / "blocks" / "fake"


@pytest.fixture
def manifest() -> Manifest:
    return load_manifest(FAKE)


def with_flags(manifest: Manifest, *flags: str) -> Manifest:
    return dataclasses.replace(manifest, command=(*manifest.command, *flags))


@pytest.fixture
def events() -> list[BlockEvent]:
    return []


@pytest.fixture
def fake(manifest: Manifest, tmp_path: Path, events: list[BlockEvent]) -> Iterator[BlockProcess]:
    block = BlockProcess(manifest, FAKE, tmp_path / "data", on_event=events.append)
    block.start()
    yield block
    block.stop()


def start(manifest: Manifest, tmp_path: Path, *flags: str, **kwargs) -> BlockProcess:
    block = BlockProcess(with_flags(manifest, *flags), FAKE, tmp_path / "data", **kwargs)
    block.start(**({"timeout": 1.0} if "--no-handshake" in flags else {}))
    return block


# Normal calls.


def test_normal_call(fake: BlockProcess) -> None:
    assert fake.running
    assert fake.call("echo", {"value": {"hello": ["world", 1]}}) == {"hello": ["world", 1]}


def test_unicode_round_trips(fake: BlockProcess) -> None:
    assert fake.call("echo", {"value": "Prüfung 3 📅"}) == "Prüfung 3 📅"


def test_block_runs_in_its_folder_with_reaper_env(fake: BlockProcess, tmp_path: Path) -> None:
    env = fake.call("env")
    assert Path(env["cwd"]) == FAKE
    assert env["REAPER_SPEC"] == "0"
    assert env["REAPER_BLOCK"] == "fake"
    assert Path(env["REAPER_DATA_DIR"]) == tmp_path / "data"
    assert (tmp_path / "data").is_dir()


def test_answers_are_matched_by_id(fake: BlockProcess) -> None:
    """A slow call and a fast one in flight together: each gets its own answer."""
    import threading

    results = {}
    slow = threading.Thread(target=lambda: results.update(slow=fake.call("sleep", {"seconds": 1})))
    slow.start()
    time.sleep(0.2)
    results["fast"] = fake.call("echo", {"value": "fast"})
    assert "slow" not in results  # the fast answer came back first
    slow.join()
    assert results == {"fast": "fast", "slow": "slept"}


def test_crlf_line_endings_are_fine(manifest: Manifest, tmp_path: Path) -> None:
    block = start(manifest, tmp_path, "--crlf")
    try:
        assert block.call("echo", {"value": 1}) == 1
    finally:
        block.stop()


# Checking calls before they are sent.


def test_unknown_action(fake: BlockProcess) -> None:
    with pytest.raises(UnknownAction, match="block 'fake' has no action 'nope' \\(actions: echo,"):
        fake.call("nope")


def test_params_are_checked_before_sending(fake: BlockProcess) -> None:
    with pytest.raises(ParamsError) as exc:
        fake.call("sleep", {"seconds": "soon", "extra": 1})
    assert exc.value.problems == [
        "unknown param 'extra' (params: seconds)",
        "'seconds': expected a number, got a string",
    ]
    with pytest.raises(ParamsError, match="missing param 'seconds' \\(float\\)"):
        fake.call("sleep")
    assert fake.running  # nothing reached the block


def test_optional_params_may_be_left_out(fake: BlockProcess, events: list[BlockEvent]) -> None:
    assert fake.call("emit", {"name": "ping"}) == "emitted"


# Errors from the block.


def test_action_error(fake: BlockProcess) -> None:
    with pytest.raises(ActionError) as exc:
        fake.call("fail")
    assert (exc.value.code, exc.value.message, exc.value.data) == (
        1000,
        "it didn't work",
        {"why": "on purpose"},
    )
    assert fake.running


def test_wrong_return_type_is_a_warning(
    fake: BlockProcess, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="reaper.process"):
        assert fake.call("wrong_type") == "a string, not an object"
    assert "fake.wrong_type returned something that doesn't match its manifest" in caplog.text


# Timeouts.


def test_timeout_leaves_block_running(fake: BlockProcess, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="reaper.process"):
        with pytest.raises(CallTimeout, match="fake.sleep did not answer within 0.3 s"):
            fake.call("sleep", {"seconds": 0.8}, timeout=0.3)
        assert fake.running
        assert fake.call("echo", {"value": "still here"}) == "still here"
        time.sleep(1.0)  # the late answer arrives meanwhile, and is dropped
        assert fake.call("echo", {"value": 2}) == 2
    assert "fake: dropped a late answer to request" in caplog.text


def test_manifest_timeout_is_used(manifest: Manifest, tmp_path: Path) -> None:
    sleep = dataclasses.replace(manifest.actions["sleep"], timeout=0.3)
    patched = dataclasses.replace(manifest, actions={**manifest.actions, "sleep": sleep})
    with BlockProcess(patched, FAKE, tmp_path / "data") as block:
        with pytest.raises(CallTimeout, match="within 0.3 s"):
            block.call("sleep", {"seconds": 2})


# Crashes and garbage.


def test_crash_mid_call(fake: BlockProcess) -> None:
    with pytest.raises(BlockCrashed) as exc:
        fake.call("crash")
    message = str(exc.value)
    assert "block 'fake' exited with code 3" in message
    assert "about to crash on purpose" in message  # its last stderr lines
    assert not fake.running
    with pytest.raises(BlockCrashed):  # later calls get the same reason
        fake.call("echo", {"value": 1})


def test_garbage_on_stdout_stops_the_block(fake: BlockProcess) -> None:
    with pytest.raises(ProtocolViolation) as exc:
        fake.call("garbage", timeout=5)
    message = str(exc.value)
    assert "wrote a line to stdout that isn't JSON" in message
    assert "hello, this is not json" in message
    assert "print logs to stderr instead" in message
    assert not fake.running
    deadline = time.monotonic() + 5
    while fake.returncode is None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert fake.returncode is not None  # it was killed


def test_answer_to_unknown_id_is_a_violation(fake: BlockProcess) -> None:
    with pytest.raises(ProtocolViolation, match="answered a request Reaper never sent"):
        fake.call("unknown_id", timeout=5)


# Handshake.


def test_banner_before_handshake(manifest: Manifest, tmp_path: Path) -> None:
    with pytest.raises(BlockStartError, match="Fake Block v1.0 starting up!"):
        start(manifest, tmp_path, "--banner")


def test_missing_action_fails_start(manifest: Manifest, tmp_path: Path) -> None:
    with pytest.raises(
        BlockStartError, match="doesn't implement echo, which its manifest promises"
    ):
        start(manifest, tmp_path, "--missing-action")


def test_extra_action_is_a_warning(
    manifest: Manifest, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="reaper.process"):
        block = start(manifest, tmp_path, "--extra-action")
    try:
        assert "reports actions that aren't in its manifest, so they can't be called: secret" in (
            caplog.text
        )
        with pytest.raises(UnknownAction):
            block.call("secret")
    finally:
        block.stop()


def test_handshake_timeout(manifest: Manifest, tmp_path: Path) -> None:
    with pytest.raises(BlockStartError, match="did not answer 'initialize' within 1 s"):
        start(manifest, tmp_path, "--no-handshake")


def test_unsupported_spec(manifest: Manifest, tmp_path: Path) -> None:
    with pytest.raises(BlockStartError, match=r"refused the handshake: unsupported spec \(it sup"):
        start(manifest, tmp_path, "--bad-spec")


def test_program_not_found(manifest: Manifest, tmp_path: Path) -> None:
    missing = dataclasses.replace(manifest, command=("no-such-program-xyz", "main.js"))
    with pytest.raises(BlockStartError, match="program 'no-such-program-xyz' not found on PATH"):
        BlockProcess(missing, FAKE, tmp_path / "data").start()


def test_resolve_command(tmp_path: Path) -> None:
    assert resolve_command(("{python}", "main.py"), tmp_path, python="py") == ["py", "main.py"]
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "tool").write_text("")
    assert resolve_command(("bin/tool", "-x"), tmp_path) == [str(tmp_path / "bin" / "tool"), "-x"]
    with pytest.raises(BlockStartError, match="not found in the block folder"):
        resolve_command(("bin/other",), tmp_path)


# Events and logs.


def test_events_reach_the_handler(fake: BlockProcess, events: list[BlockEvent]) -> None:
    fake.call("emit", {"name": "ping", "payload": {"n": 1}})
    assert events == [BlockEvent("fake", "ping", {"n": 1})]
    assert events[0].full_name == "fake.ping"


def test_event_right_after_handshake_is_not_too_early(manifest: Manifest, tmp_path: Path) -> None:
    """Regression: the reader thread used to see this event before start() said 'ready'."""
    for _ in range(5):  # it was a race, so try a few times
        seen: list[BlockEvent] = []
        block = start(manifest, tmp_path, "--event-after-init", on_event=seen.append)
        try:
            # The event may arrive a moment after start() returns; that's fine. What
            # matters is that it arrives, and that the block wasn't killed for it.
            deadline = time.monotonic() + 5
            while not seen and time.monotonic() < deadline:
                time.sleep(0.01)
            assert block.running
            assert seen == [BlockEvent("fake", "ping", {"n": 0})]
        finally:
            block.stop()


def test_undeclared_events_are_dropped(
    fake: BlockProcess, events: list[BlockEvent], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="reaper.process"):
        fake.call("emit", {"name": "surprise", "payload": {}})
    assert events == []
    assert "dropped event 'surprise', which is not in its manifest" in caplog.text


def test_bad_payload_is_a_warning_but_delivered(
    fake: BlockProcess, events: list[BlockEvent], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="reaper.process"):
        fake.call("emit", {"name": "ping", "payload": {"n": "one"}})
    assert events == [BlockEvent("fake", "ping", {"n": "one"})]
    assert "fake.ping payload doesn't match its manifest" in caplog.text


def test_stderr_goes_to_the_log(
    manifest: Manifest, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="reaper.block.fake"):
        with BlockProcess(manifest, FAKE, tmp_path / "data") as block:
            block.call("echo", {"value": 1})
    records = [(r.name, r.levelname, r.getMessage()) for r in caplog.records]
    assert ("reaper.block.fake", "INFO", "fake block started") in records


# Shutdown.


def test_graceful_shutdown(manifest: Manifest, tmp_path: Path) -> None:
    block = BlockProcess(manifest, FAKE, tmp_path / "data")
    block.start()
    block.stop()
    assert block.returncode == 0
    assert not block.running
    with pytest.raises(BlockError, match="not running"):
        block.call("echo", {"value": 1})


def test_stuck_block_is_killed_after_grace(manifest: Manifest, tmp_path: Path) -> None:
    block = start(manifest, tmp_path, "--ignore-shutdown")
    started = time.monotonic()
    block.stop(grace=0.5)
    assert time.monotonic() - started < 5
    assert block.returncode not in (None, 0)  # killed, not exited


def test_stop_twice_is_harmless(fake: BlockProcess) -> None:
    fake.stop()
    fake.stop()


# Several blocks.


def test_manager_runs_blocks_by_name(manifest: Manifest, reaper_home: Path) -> None:
    home = ensure_home()
    seen: list[BlockEvent] = []
    other = dataclasses.replace(manifest, name="other")
    with BlockManager(home, on_event=seen.append) as manager:
        manager.start(manifest, FAKE)
        manager.start(other, FAKE)
        assert manager.names == ["fake", "other"]
        assert manager.call("fake", "echo", {"value": "a"}) == "a"
        assert manager.call("other", "env")["REAPER_BLOCK"] == "other"
        assert Path(manager.call("other", "env")["REAPER_DATA_DIR"]) == home.data / "other"
        manager.call("other", "emit", {"name": "ping", "payload": {"n": 2}})
        with pytest.raises(BlockError, match="block 'nope' is not running"):
            manager.call("nope", "echo")
    assert seen == [BlockEvent("other", "ping", {"n": 2})]
    assert manager.names == []
