"""reaper_sdk: write a Soul Block in Python in a few lines.

A whole block::

    from reaper_sdk import action, run

    @action
    def greet(name: str) -> str:
        "Say hello."
        return f"Hello, {name}!"

    run()

with ``command = ["{python}", "main.py"]`` in its ``soul.toml``.

What the SDK does for you (docs/spec/protocol.md):

- answers ``initialize`` with the actions you registered, and ``shutdown``
- calls your function with the request's params as keyword arguments
- turns your return value into JSON (``datetime``/``date`` become ISO strings,
  tuples and sets become lists, ``Path`` becomes a string)
- turns exceptions into protocol errors: raise :class:`ActionError` for "it
  didn't work" (code 1000), anything else becomes an internal error (-32603) with
  the traceback in the log
- keeps stdout clean: ``print()`` inside your block goes to stderr (the log), so
  it can't break the protocol
- :func:`emit` sends events, from any thread, and holds them until the handshake
- :data:`log` writes to Reaper's log with the right level

The SDK is the standard library only, so a block needs nothing installed.
Requests are handled one at a time, in order. Start your own thread (like the
clock's minute ticker) if the block has background work.
"""

from __future__ import annotations

import datetime as _dt
import inspect
import json
import logging
import os
import sys
import threading
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

__all__ = ["ActionError", "action", "data_dir", "emit", "log", "run"]

SPEC = "0"

# Error codes (docs/spec/protocol.md#codes).
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
ACTION_FAILED = 1000
NOT_INITIALIZED = 1001
UNSUPPORTED_SPEC = 1002


class ActionError(Exception):
    """Raise this from an action when it can't do what was asked.

    ``message`` should say what went wrong and how to fix it: the user, or the
    LLM in later phases, reads it. ``code`` defaults to 1000 (action failed);
    blocks may use their own codes from 2000 up.
    """

    def __init__(self, message: str, *, code: int = ACTION_FAILED, data: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.data = data


# --- Logging ---------------------------------------------------------------------


class _LevelFirst(logging.Formatter):
    """'WARNING disk almost full': the level-prefix format Reaper reads from stderr."""

    def format(self, record: logging.LogRecord) -> str:
        level = "ERROR" if record.levelno >= logging.ERROR else record.levelname
        message = record.getMessage()
        if record.exc_info:
            message += "\n" + self.formatException(record.exc_info)
        # One log entry per line: indent continuation lines so they stay readable.
        first, *rest = message.splitlines() or [""]
        return "\n".join([f"{level} {first}", *(f"{level}   {line}" for line in rest)])


log = logging.getLogger("reaper_sdk")
"""Your block's logger. ``log.info(...)``, ``log.warning(...)`` end up in Reaper's log."""

_handler = logging.StreamHandler(sys.stderr)
_handler.setFormatter(_LevelFirst())
log.addHandler(_handler)
log.setLevel(logging.DEBUG)
log.propagate = False


# --- Registering actions ---------------------------------------------------------

_actions: dict[str, Callable[..., Any]] = {}


def action[F: Callable[..., Any]](fn: F | None = None, *, name: str | None = None) -> Any:
    """Register a function as an action.

    Use it bare (``@action``), and the action gets the function's name, or with
    a name (``@action(name="list_events")``). The name must match the manifest.
    """

    def register(f: F) -> F:
        action_name = name or f.__name__
        if action_name in _actions:
            raise ValueError(f"action '{action_name}' is registered twice")
        _actions[action_name] = f
        return f

    if fn is not None:
        return register(fn)
    return register


def data_dir() -> Path:
    """The block's own data folder (``REAPER_DATA_DIR``), created if needed.

    Outside Reaper (running the block by hand) this falls back to ``./data``.
    """
    folder = os.environ.get("REAPER_DATA_DIR")
    path = Path(folder) if folder else Path("data")
    path.mkdir(parents=True, exist_ok=True)
    return path


# --- Events ----------------------------------------------------------------------


def emit(event: str, payload: dict[str, Any] | None = None) -> None:
    """Announce an event. Safe to call from any thread.

    Events emitted before Reaper's handshake are held and sent right after it.
    Events after shutdown are dropped.
    """
    _connection.emit(event, payload or {})


# --- The protocol loop -----------------------------------------------------------


class _Connection:
    def __init__(self) -> None:
        self.out: BinaryIO | None = None
        self.lock = threading.Lock()
        self.state = "new"  # "new" -> "ready" -> "closed"
        self.held_events: list[dict[str, Any]] = []

    def send(self, message: dict[str, Any]) -> None:
        line = json.dumps(message, ensure_ascii=False, separators=(",", ":"), default=_to_json)
        with self.lock:
            if self.out is None or self.state == "closed":
                return
            self.out.write(line.encode("utf-8") + b"\n")
            self.out.flush()

    def emit(self, event: str, payload: dict[str, Any]) -> None:
        message = {
            "jsonrpc": "2.0",
            "method": "event",
            "params": {"name": event, "payload": payload},
        }
        try:
            json.dumps(message, default=_to_json)
        except (TypeError, ValueError) as e:
            raise TypeError(f"payload of event '{event}' can't be turned into JSON: {e}") from e
        with self.lock:
            if self.state == "new":
                self.held_events.append(message)
                return
            if self.state == "closed":
                return
        self.send(message)

    def ready(self) -> None:
        with self.lock:
            self.state = "ready"
            held, self.held_events = self.held_events, []
        for message in held:
            self.send(message)

    def close(self) -> None:
        with self.lock:
            self.state = "closed"


_connection = _Connection()


def run() -> None:
    """Serve requests from Reaper until ``shutdown``, or until stdin closes.

    Call it once, at the end of your block's main file.
    """
    # Keep the real stdout for protocol messages only. Anything else that writes
    # to sys.stdout (print, a library) goes to stderr, i.e. into Reaper's log.
    _connection.out = sys.stdout.buffer
    sys.stdout = sys.stderr
    stdin = sys.stdin.buffer

    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        if _handle(line) == "shutdown":
            break
    _connection.close()


def _handle(line: bytes) -> str | None:
    try:
        message = json.loads(line)
    except ValueError:
        _error(None, PARSE_ERROR, "not valid JSON")
        return None
    if not isinstance(message, dict) or not isinstance(message.get("method"), str):
        request_id = message.get("id") if isinstance(message, dict) else None
        _error(request_id, INVALID_REQUEST, "not a JSON-RPC request")
        return None
    if "id" not in message:
        return None  # a notification: v0 has none for blocks, ignore unknown ones

    request_id, method = message["id"], message["method"]
    params = message.get("params", {})

    if method == "initialize":
        spec = params.get("spec") if isinstance(params, dict) else None
        if spec != SPEC:
            _error(
                request_id,
                UNSUPPORTED_SPEC,
                f"this block speaks spec {SPEC!r}, not {spec!r}",
                {"supported": [SPEC]},
            )
            return None
        _result(request_id, {"spec": SPEC, "actions": list(_actions)})
        _connection.ready()
        return None
    if _connection.state != "ready":
        _error(request_id, NOT_INITIALIZED, "the first request must be 'initialize'")
        return None
    if method == "shutdown":
        _result(request_id, None)
        return "shutdown"

    fn = _actions.get(method)
    if fn is None:
        _error(request_id, METHOD_NOT_FOUND, f"no action '{method}'")
        return None
    if not isinstance(params, dict):
        _error(request_id, INVALID_PARAMS, "params must be an object of named values")
        return None
    try:
        inspect.signature(fn).bind(**params)
    except TypeError as e:
        _error(request_id, INVALID_PARAMS, f"bad params for '{method}': {e}")
        return None

    try:
        result = fn(**params)
    except ActionError as e:
        _error(request_id, e.code, e.message, e.data)
        return None
    except Exception as e:
        log.error("action '%s' failed:\n%s", method, traceback.format_exc().rstrip())
        _error(request_id, INTERNAL_ERROR, f"internal error in '{method}': {type(e).__name__}: {e}")
        return None

    try:
        _result(request_id, result)
    except (TypeError, ValueError) as e:
        _error(
            request_id, INTERNAL_ERROR, f"the result of '{method}' can't be turned into JSON: {e}"
        )
    return None


def _result(request_id: Any, result: Any) -> None:
    _connection.send({"jsonrpc": "2.0", "id": request_id, "result": result})


def _error(request_id: Any, code: int, message: str, data: Any = None) -> None:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    _connection.send({"jsonrpc": "2.0", "id": request_id, "error": error})


def _to_json(value: Any) -> Any:
    """JSON for the types blocks commonly return."""
    if isinstance(value, _dt.datetime | _dt.date | _dt.time):
        return value.isoformat()
    if isinstance(value, tuple | set | frozenset):
        return list(value)
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"{type(value).__name__} is not JSON-serializable")
