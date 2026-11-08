"""The Python SDK, tested at the wire level and through the process manager."""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from reaper.manifest import load_manifest
from reaper.process import ActionError, BlockEvent, BlockProcess

DEMO = Path(__file__).parent / "fixtures" / "blocks" / "sdk_demo"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"spec": "0"}}


def converse(*messages: Any, data_dir: Path | None = None) -> tuple[list[dict], str, int]:
    """Send raw lines to the demo block, close stdin, return (messages out, stderr, exit code)."""
    lines = [m if isinstance(m, str) else json.dumps(m) for m in messages]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if data_dir is not None:
        env["REAPER_DATA_DIR"] = str(data_dir)
    done = subprocess.run(
        [sys.executable, "main.py"],
        cwd=DEMO,
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=30,
    )
    out = [json.loads(line) for line in done.stdout.splitlines()]  # every line must be JSON
    return out, done.stderr, done.returncode


def call(request_id: int, method: str, **params: Any) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


def by_id(messages: list[dict]) -> dict[Any, dict]:
    return {m["id"]: m for m in messages if "id" in m}


def test_handshake_reports_registered_actions() -> None:
    out, _, code = converse(INIT)
    assert out[0] == {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "spec": "0",
            "actions": [
                "add",
                "today",
                "boom",
                "find",
                "chatty",
                "ping",
                "unserializable",
                "where",
            ],
        },
    }
    assert code == 0  # exits when stdin closes


def test_event_emitted_before_handshake_is_held() -> None:
    out, _, _ = converse(INIT)
    assert out[1] == {
        "jsonrpc": "2.0",
        "method": "event",
        "params": {"name": "ping", "payload": {"n": 0}},
    }


def test_calls_and_results() -> None:
    out, _, _ = converse(INIT, call(2, "add", a=2, b=3), call(3, "add", a=2), call(4, "today"))
    replies = by_id(out)
    assert replies[2]["result"] == 5
    assert replies[3]["result"] == 2  # b has a default in Python
    assert replies[4]["result"] == {"date": "2026-11-08", "tags": ["a", "b"]}


def test_action_error_becomes_code_1000() -> None:
    out, _, _ = converse(INIT, call(2, "find", id="x1"))
    assert by_id(out)[2]["error"] == {
        "code": 1000,
        "message": "No item with id 'x1'.",
        "data": {"id": "x1"},
    }


def test_unexpected_exception_is_internal_error_with_traceback_in_log() -> None:
    out, err, _ = converse(INIT, call(2, "boom"))
    error = by_id(out)[2]["error"]
    assert error["code"] == -32603
    assert error["message"] == "internal error in 'boom': ValueError: something broke"
    assert "ERROR action 'boom' failed:" in err
    assert "ValueError: something broke" in err
    assert all(line.startswith("ERROR") for line in err.splitlines() if "Traceback" in line)


def test_bad_params() -> None:
    out, _, _ = converse(INIT, call(2, "add", a=1, c=2), call(3, "add"))
    replies = by_id(out)
    assert replies[2]["error"]["code"] == -32602
    assert "unexpected keyword argument 'c'" in replies[2]["error"]["message"]
    assert replies[3]["error"]["code"] == -32602
    assert "missing a required argument: 'a'" in replies[3]["error"]["message"]


def test_unknown_action_and_protocol_errors() -> None:
    out, _, _ = converse(
        call(1, "add", a=1),  # before initialize
        INIT | {"id": 2},
        call(3, "nope"),
        "this is not json",
        json.dumps({"jsonrpc": "2.0", "id": 4}),  # no method
        json.dumps({"jsonrpc": "2.0", "method": "some/notification"}),  # ignored
    )
    replies = by_id(out)
    assert replies[1]["error"]["code"] == 1001
    assert replies[3]["error"] == {"code": -32601, "message": "no action 'nope'"}
    assert replies[None]["error"]["code"] == -32700
    assert replies[4]["error"]["code"] == -32600


def test_wrong_spec_is_refused() -> None:
    out, _, _ = converse(INIT | {"params": {"spec": "7"}})
    assert out[0]["error"]["code"] == 1002
    assert out[0]["error"]["data"] == {"supported": ["0"]}


def test_print_goes_to_stderr_not_stdout() -> None:
    out, err, _ = converse(INIT, call(2, "chatty"))
    assert by_id(out)[2]["result"] == "ok"  # and every stdout line parsed as JSON
    assert "a stray print that must not reach stdout" in err


def test_unserializable_result() -> None:
    out, _, _ = converse(INIT, call(2, "unserializable"))
    error = by_id(out)[2]["error"]
    assert error["code"] == -32603
    assert "can't be turned into JSON" in error["message"]


def test_shutdown_stops_reading(tmp_path: Path) -> None:
    out, _, code = converse(INIT, call(2, "shutdown"), call(3, "add", a=1))
    replies = by_id(out)
    assert replies[2]["result"] is None
    assert 3 not in replies  # nothing after shutdown
    assert code == 0


def test_log_lines_have_level_prefix() -> None:
    _, err, _ = converse(INIT)
    assert "WARNING demo block starting" in err.splitlines()


def test_data_dir_uses_reaper_data_dir(tmp_path: Path) -> None:
    out, _, _ = converse(INIT, call(2, "where"), data_dir=tmp_path / "d")
    assert Path(by_id(out)[2]["result"]) == tmp_path / "d"
    assert (tmp_path / "d").is_dir()


def test_sdk_block_through_the_process_manager(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    events: list[BlockEvent] = []
    with caplog.at_level(logging.INFO):
        with BlockProcess(
            load_manifest(DEMO), DEMO, tmp_path / "data", on_event=events.append
        ) as b:
            assert b.call("add", {"a": 40, "b": 2}) == 42
            assert b.call("ping", {"n": 7}) == "pinged"
            with pytest.raises(ActionError, match="No item with id 'q'"):
                b.call("find", {"id": "q"})
            assert b.call("chatty") == "ok"
    assert events == [
        BlockEvent("sdk_demo", "ping", {"n": 0}),
        BlockEvent("sdk_demo", "ping", {"n": 7}),
    ]
    block_log = [
        (r.levelname, r.getMessage()) for r in caplog.records if r.name == "reaper.block.sdk_demo"
    ]
    assert ("WARNING", "demo block starting") in block_log
    assert ("INFO", "a stray print that must not reach stdout") in block_log
    assert b.returncode == 0
