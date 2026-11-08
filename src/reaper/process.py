"""Run Soul Blocks as child processes and talk to them (docs/spec/protocol.md).

:class:`BlockProcess` is one running block::

    with BlockProcess(manifest, folder, data_dir) as clock:   # starts + handshakes
        clock.call("now")                                    # -> {"time": ...}
                                                             # shutdown on exit

:class:`BlockManager` runs several blocks at once, by name.

How it works: each block gets two helper threads. One reads its stdout, matches
each answer to the waiting call by ``id`` and hands events to ``on_event``. The
other copies its stderr into Reaper's log. ``call()`` writes a request and waits
on a ``Future`` with a time limit. Threads rather than asyncio, because the code
that uses blocks (the CLI now, Tethers later) is plain synchronous Python (D22).
"""

from __future__ import annotations

import collections
import itertools
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reaper import __version__
from reaper.home import Home
from reaper.logs import block_logger, log_block_line
from reaper.manifest import Field, Manifest
from reaper.types import check_value

log = logging.getLogger("reaper.process")

SPEC = "0"
HANDSHAKE_TIMEOUT = 10.0
DEFAULT_CALL_TIMEOUT = 30.0
SHUTDOWN_GRACE = 2.0
STDERR_TAIL = 20  # lines of stderr kept for crash reports

# Reaper error codes (docs/spec/protocol.md#codes).
ACTION_FAILED = 1000
UNSUPPORTED_SPEC = 1002


# --- Errors ----------------------------------------------------------------------


class BlockError(Exception):
    """Something went wrong with a block. All errors below are BlockErrors."""


class BlockStartError(BlockError):
    """The block couldn't be started, or failed its handshake."""


class UnknownAction(BlockError):
    """The manifest has no action with that name."""


class ParamsError(BlockError):
    """The params don't match the manifest. Nothing was sent to the block."""

    def __init__(self, message: str, problems: list[str]) -> None:
        super().__init__(message)
        self.problems = problems


class CallTimeout(BlockError):
    """The block didn't answer in time. It is still running."""


class BlockCrashed(BlockError):
    """The block exited (or closed stdout) while calls were waiting."""


class ProtocolViolation(BlockError):
    """The block wrote something that isn't a valid message. It has been stopped."""


class ActionError(BlockError):
    """The block answered with an error."""

    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


@dataclass(frozen=True)
class BlockEvent:
    """An event a block emitted: ``block.name`` with its ``payload``."""

    block: str
    name: str
    payload: dict[str, Any]

    @property
    def full_name(self) -> str:
        return f"{self.block}.{self.name}"


EventHandler = Callable[[BlockEvent], None]


# --- Starting a block ------------------------------------------------------------


def resolve_command(
    command: tuple[str, ...], folder: Path, python: str = sys.executable
) -> list[str]:
    """Turn ``run.command`` into something ``subprocess`` can start.

    Substitutes ``{python}`` and finds the program: a bare name on PATH (with
    Windows extensions, so ``npm`` finds ``npm.cmd``), or a path inside the block
    folder. Raises :class:`BlockStartError` if it isn't there.
    """
    args = [python if part == "{python}" else part for part in command]
    program = args[0]
    if command[0] == "{python}":
        return args
    if "/" in program:
        local = folder / program
        found = shutil.which(str(local)) or (str(local) if local.is_file() else None)
        if found is None:
            raise BlockStartError(f"program '{program}' not found in the block folder {folder}")
    else:
        found = shutil.which(program)
        if found is None:
            raise BlockStartError(
                f"program '{program}' not found on PATH. Is it installed? "
                "(Open a new terminal after installing it.)"
            )
    return [found, *args[1:]]


def block_env(manifest: Manifest, data_dir: Path) -> dict[str, str]:
    """The environment a block runs with (docs/spec/protocol.md#starting-a-block)."""
    env = dict(os.environ)
    env.update(
        {
            "REAPER_SPEC": SPEC,
            "REAPER_BLOCK": manifest.name,
            "REAPER_DATA_DIR": str(data_dir),
            # Python blocks that don't use the SDK still get UTF-8 pipes.
            "PYTHONIOENCODING": "utf-8",
        }
    )
    return env


# --- One running block -----------------------------------------------------------


class BlockProcess:
    """One Soul Block running as a child process.

    ``start()`` launches it and performs the handshake; ``call()`` runs an action;
    ``stop()`` shuts it down. Also a context manager that does start/stop.
    """

    def __init__(
        self,
        manifest: Manifest,
        folder: Path,
        data_dir: Path,
        *,
        on_event: EventHandler | None = None,
        default_timeout: float = DEFAULT_CALL_TIMEOUT,
        python: str = sys.executable,
    ) -> None:
        self.manifest = manifest
        self.name = manifest.name
        self.folder = Path(folder)
        self.data_dir = Path(data_dir)
        self.on_event = on_event
        self.default_timeout = default_timeout
        self.python = python

        self._proc: subprocess.Popen[bytes] | None = None
        # "new" -> "starting" -> "answered" -> "ready" -> "stopping" -> "stopped",
        # or "dead" on failure. "answered": the block has answered initialize (so it
        # may emit events now) but start() hasn't finished checking the answer yet.
        self._state = "new"
        self._init_id: int | None = None
        self._early_events: list[BlockEvent] = []  # events while "answered"
        self._failure: BlockError | None = None  # why it died, for later calls
        self._lock = threading.Lock()  # guards _pending, _abandoned, _state, stdin writes
        self._ids = itertools.count(1)
        self._pending: dict[int, Future[Any]] = {}
        self._abandoned: set[int] = set()  # ids we stopped waiting for (timed out)
        self._stderr_tail: collections.deque[str] = collections.deque(maxlen=STDERR_TAIL)
        self._threads: list[threading.Thread] = []
        self._blog = block_logger(self.name)

    # Context manager.

    def __enter__(self) -> BlockProcess:
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()

    @property
    def running(self) -> bool:
        return self._state == "ready"

    @property
    def pid(self) -> int | None:
        return self._proc.pid if self._proc else None

    @property
    def returncode(self) -> int | None:
        return self._proc.returncode if self._proc else None

    # Lifecycle.

    def start(self, timeout: float = HANDSHAKE_TIMEOUT) -> None:
        """Launch the block and perform the handshake."""
        if self._state != "new":
            raise BlockError(f"block '{self.name}' was already started")
        args = resolve_command(self.manifest.command, self.folder, self.python)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        log.debug("%s: starting %s in %s", self.name, args, self.folder)
        try:
            self._proc = subprocess.Popen(
                args,
                cwd=self.folder,
                env=block_env(self.manifest, self.data_dir),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
        except OSError as e:
            self._state = "dead"
            raise BlockStartError(f"block '{self.name}' could not be started: {e}") from e

        self._state = "starting"
        self._spawn_thread(self._read_stdout, "stdout")
        self._spawn_thread(self._read_stderr, "stderr")

        try:
            self._init_id, handshake = self._request(
                "initialize", {"spec": SPEC, "reaper": __version__, "block": self.name}
            )
            reply = handshake.result(timeout)
        except FutureTimeout:
            self._abort()
            raise BlockStartError(
                f"block '{self.name}' did not answer 'initialize' within {timeout:g} s"
            ) from None
        except ActionError as e:
            self._abort()
            detail = ""
            if e.code == UNSUPPORTED_SPEC and isinstance(e.data, dict):
                detail = f" (it supports {e.data.get('supported')}, Reaper speaks {SPEC!r})"
            raise BlockStartError(
                f"block '{self.name}' refused the handshake: {e.message}{detail}"
            ) from e
        except BlockError as e:
            self._abort()
            raise BlockStartError(f"block '{self.name}' failed to start: {e}") from e

        try:
            self._check_handshake(reply)
        except BlockStartError:
            self._abort()
            raise
        with self._lock:
            if self._state == "answered":
                self._state = "ready"
            early, self._early_events = self._early_events, []
        if self._state != "ready":
            self._abort()
            raise BlockStartError(f"block '{self.name}' failed to start: {self._failure}")
        log.debug("%s: ready (pid %s)", self.name, self.pid)
        for event in early:  # events it emitted right after answering initialize
            self._deliver(event)

    def stop(self, grace: float = SHUTDOWN_GRACE) -> None:
        """Ask the block to shut down; kill it if it hasn't exited after ``grace`` s."""
        proc = self._proc
        if proc is None:
            self._state = "stopped"
            return
        deadline = time.monotonic() + grace
        if self._state == "ready":
            self._state = "stopping"
            try:
                self._request("shutdown", {})[1].result(grace)
            except (FutureTimeout, BlockError):
                pass  # it gets killed below if it doesn't exit
        self._close_stdin()
        try:
            proc.wait(max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            log.warning("%s: did not exit within %g s of shutdown, killing it", self.name, grace)
            self._kill()
        self._join_threads()
        self._fail_pending(BlockError(f"block '{self.name}' was stopped"))
        if self._state != "dead":
            self._state = "stopped"
        log.debug("%s: stopped (exit code %s)", self.name, proc.returncode)

    # Calls.

    def call(
        self, action: str, params: Mapping[str, Any] | None = None, *, timeout: float | None = None
    ) -> Any:
        """Run one action and return its result.

        Params are checked against the manifest first. Raises :class:`ActionError`
        if the block reports a failure, and other :class:`BlockError` subclasses
        for timeouts, crashes and bad params.
        """
        spec = self.manifest.actions.get(action)
        if spec is None:
            known = ", ".join(self.manifest.actions) or "none"
            raise UnknownAction(f"block '{self.name}' has no action '{action}' (actions: {known})")
        params = dict(params or {})
        problems = check_fields(spec.params, params)
        if problems:
            raise ParamsError(
                f"bad params for {self.name}.{action}: " + "; ".join(problems), problems
            )
        if self._state != "ready":
            raise self._failure or BlockError(f"block '{self.name}' is not running")

        limit = timeout or spec.timeout or self.default_timeout
        request_id, future = self._request(action, params)
        try:
            result = future.result(limit)
        except FutureTimeout:
            with self._lock:
                if self._pending.pop(request_id, None) is not None:
                    self._abandoned.add(request_id)
            raise CallTimeout(
                f"{self.name}.{action} did not answer within {limit:g} s "
                "(the block is still running)"
            ) from None

        problem = check_value(spec.returns, result)
        if problem:
            log.warning(
                "%s.%s returned something that doesn't match its manifest (%s): %s",
                self.name,
                action,
                spec.returns,
                problem,
            )
        return result

    # Internals: writing.

    def _request(self, method: str, params: dict[str, Any]) -> tuple[int, Future[Any]]:
        """Send a request; return its id and a Future for the answer."""
        future: Future[Any] = Future()
        with self._lock:
            request_id = next(self._ids)
            self._pending[request_id] = future
            message = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
            try:
                self._write(message)
            except BlockError as e:
                self._pending.pop(request_id, None)
                future.set_exception(e)
        return request_id, future

    def _write(self, message: dict[str, Any]) -> None:
        """Write one message to stdin. Call with ``self._lock`` held."""
        assert self._proc is not None and self._proc.stdin is not None
        line = json.dumps(message, ensure_ascii=False, separators=(",", ":"))
        log.debug("%s -> %s", self.name, line)
        try:
            self._proc.stdin.write(line.encode("utf-8") + b"\n")
            self._proc.stdin.flush()
        except (OSError, ValueError) as e:  # ValueError: stdin already closed
            raise self._failure or BlockCrashed(
                f"block '{self.name}' is not accepting input (it may have exited)"
            ) from e

    def _close_stdin(self) -> None:
        with self._lock:
            if self._proc and self._proc.stdin and not self._proc.stdin.closed:
                try:
                    self._proc.stdin.close()
                except OSError:
                    pass

    # Internals: reading (these run on the helper threads).

    def _spawn_thread(self, target: Callable[[], None], what: str) -> None:
        thread = threading.Thread(target=target, name=f"reaper-{self.name}-{what}", daemon=True)
        thread.start()
        self._threads.append(thread)

    def _read_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        try:
            for raw in self._proc.stdout:
                line = raw.rstrip(b"\r\n")
                if not line.strip():
                    continue
                text = line.decode("utf-8", errors="replace")
                log.debug("%s <- %s", self.name, text)
                if self._state in ("stopped", "dead"):
                    continue
                try:
                    self._handle_line(text)
                except ProtocolViolation as e:
                    self._die(e)
                    return
        except (OSError, ValueError):  # the pipe was closed under us by stop()
            return
        self._on_stdout_closed()

    def _handle_line(self, text: str) -> None:
        try:
            message = json.loads(text)
        except json.JSONDecodeError:
            raise self._violation("wrote a line to stdout that isn't JSON", text) from None
        if not isinstance(message, dict):
            raise self._violation("wrote JSON to stdout that isn't an object", text)
        if message.get("jsonrpc") != "2.0":
            raise self._violation('sent a message without "jsonrpc": "2.0"', text)

        if "method" in message:
            if "id" in message:
                self._refuse_request(message)
            elif message["method"] == "event":
                self._handle_event(message.get("params"), text)
            else:
                log.warning("%s: ignoring unknown notification %r", self.name, message["method"])
            return
        if "id" in message:
            self._handle_response(message, text)
            return
        raise self._violation("sent a message that is neither a response nor a notification", text)

    def _handle_response(self, message: dict[str, Any], text: str) -> None:
        has_result, has_error = "result" in message, "error" in message
        if has_result == has_error:
            raise self._violation("sent a response with both or neither of result/error", text)
        if self._state == "stopped":
            return
        request_id = message["id"]
        with self._lock:
            future = self._pending.pop(request_id, None) if isinstance(request_id, int) else None
            late = request_id in self._abandoned
            self._abandoned.discard(request_id)
            if request_id == self._init_id and self._state == "starting" and has_result:
                # From here on the block may emit events. Mark it on this (reader)
                # thread, before reading the next line, or an event sent right after
                # the answer would look like it came too early.
                self._state = "answered"
        if future is None:
            if late:
                log.info("%s: dropped a late answer to request %s", self.name, request_id)
                return
            raise self._violation(f"answered a request Reaper never sent (id {request_id!r})", text)

        if has_result:
            future.set_result(message["result"])
            return
        error = message["error"]
        if (
            not isinstance(error, dict)
            or not isinstance(error.get("code"), int)
            or not isinstance(error.get("message"), str)
        ):
            violation = self._violation("sent an error without an integer code and a message", text)
            future.set_exception(violation)
            raise violation
        future.set_exception(ActionError(error["code"], error["message"], error.get("data")))

    def _handle_event(self, params: Any, text: str) -> None:
        if self._state == "starting":
            raise self._violation("emitted an event before answering 'initialize'", text)
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            raise self._violation("emitted an event without a name", text)
        name = params["name"]
        payload = params.get("payload", {})
        spec = self.manifest.events.get(name)
        if spec is None:
            log.warning("%s: dropped event '%s', which is not in its manifest", self.name, name)
            return
        if not isinstance(payload, dict):
            log.warning("%s: dropped event '%s': its payload is not an object", self.name, name)
            return
        problems = check_fields(spec.payload, payload)
        if problems:
            log.warning(
                "%s.%s payload doesn't match its manifest: %s", self.name, name, "; ".join(problems)
            )
        event = BlockEvent(self.name, name, payload)
        log.info("event %s %s", event.full_name, json.dumps(payload, ensure_ascii=False))
        with self._lock:
            if self._state == "answered":  # start() delivers it once the handshake checks out
                self._early_events.append(event)
                return
        self._deliver(event)

    def _deliver(self, event: BlockEvent) -> None:
        if self.on_event is not None:
            try:
                self.on_event(event)
            except Exception:
                log.exception("event handler failed for %s", event.full_name)

    def _refuse_request(self, message: dict[str, Any]) -> None:
        log.warning(
            "%s: sent a request (%r); blocks can't make requests in v0",
            self.name,
            message["method"],
        )
        reply = {
            "jsonrpc": "2.0",
            "id": message["id"],
            "error": {"code": -32601, "message": "blocks can't send requests to Reaper in v0"},
        }
        with self._lock:
            try:
                self._write(reply)
            except BlockError:
                pass

    def _on_stdout_closed(self) -> None:
        """stdout reached end-of-file: normal after shutdown, a crash otherwise."""
        assert self._proc is not None
        try:
            code = self._proc.wait(1.0)
        except subprocess.TimeoutExpired:
            code = None
        if self._state in ("stopping", "stopped", "dead"):
            return
        # Give the stderr thread a moment to collect the block's last words.
        for thread in self._threads:
            if thread is not threading.current_thread() and thread.name.endswith("stderr"):
                thread.join(1.0)
        how = f"exited with code {code}" if code is not None else "closed its stdout"
        self._die(BlockCrashed(f"block '{self.name}' {how}{self._stderr_summary()}"))

    def _read_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        try:
            for raw in self._proc.stderr:
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.strip():
                    self._stderr_tail.append(line)
                    log_block_line(self._blog, line)
        except (OSError, ValueError):  # the pipe was closed under us by stop()
            return

    # Internals: failure.

    def _violation(self, what: str, line: str) -> ProtocolViolation:
        shown = line if len(line) <= 200 else line[:200] + "..."
        return ProtocolViolation(
            f"block '{self.name}' {what}, so it was stopped. The line was: {shown}\n"
            "(stdout is only for protocol messages; print logs to stderr instead)"
        )

    def _die(self, error: BlockError) -> None:
        """Record why the block died, fail every waiting call, and kill it."""
        with self._lock:
            if self._state in ("stopped", "dead"):
                return
            self._state = "dead"
            self._failure = error
        # INFO, not ERROR: the error is raised to whoever is calling, who reports it.
        log.info("%s", error)
        self._fail_pending(error)
        self._kill()

    def _fail_pending(self, error: BlockError) -> None:
        with self._lock:
            pending, self._pending = self._pending, {}
        for future in pending.values():
            if not future.done():
                future.set_exception(error)

    def _kill(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.kill()
            try:
                self._proc.wait(5.0)
            except subprocess.TimeoutExpired:
                log.error("%s: could not kill process %s", self.name, self._proc.pid)
        if self._state not in ("stopped", "dead"):
            self._state = "dead"
        self._close_stdin()

    def _abort(self) -> None:
        """Clean up after a failed start: kill, then close the pipes."""
        self._kill()
        self._join_threads()

    def _join_threads(self) -> None:
        for thread in self._threads:
            if thread is not threading.current_thread():
                thread.join(2.0)
        for stream in (self._proc.stdout, self._proc.stderr) if self._proc else ():
            if stream is not None:
                stream.close()

    def _stderr_summary(self) -> str:
        if not self._stderr_tail:
            return " (it wrote nothing to stderr)"
        tail = "\n".join(f"    {line}" for line in list(self._stderr_tail)[-5:])
        return f". Last lines of its stderr:\n{tail}"

    # Handshake.

    def _check_handshake(self, reply: Any) -> None:
        if not isinstance(reply, dict):
            raise BlockStartError(f"block '{self.name}' answered 'initialize' with {reply!r}")
        if reply.get("spec") != SPEC:
            raise BlockStartError(
                f"block '{self.name}' speaks spec {reply.get('spec')!r}, Reaper speaks {SPEC!r}"
            )
        reported = reply.get("actions")
        if not isinstance(reported, list) or not all(isinstance(a, str) for a in reported):
            raise BlockStartError(
                f"block '{self.name}' answered 'initialize' without a list of actions"
            )
        declared = list(self.manifest.actions)
        missing = [a for a in declared if a not in reported]
        if missing:
            raise BlockStartError(
                f"block '{self.name}' doesn't implement {', '.join(missing)}, "
                f"which its manifest promises (it reports: {', '.join(reported) or 'nothing'})"
            )
        extra = [a for a in reported if a not in declared]
        if extra:
            log.warning(
                "%s: reports actions that aren't in its manifest, so they can't be called: %s",
                self.name,
                ", ".join(extra),
            )
        events = reply.get("events")
        if isinstance(events, list):
            declared_events = set(self.manifest.events)
            if set(events) != declared_events:
                log.warning(
                    "%s: reports events %s, but its manifest declares %s",
                    self.name,
                    sorted(events),
                    sorted(declared_events),
                )


def check_fields(fields: Mapping[str, Field], values: Mapping[str, Any]) -> list[str]:
    """Check params (or an event payload) against the manifest's fields."""
    problems = []
    for name in values:
        if name not in fields:
            known = ", ".join(fields) or "none"
            problems.append(f"unknown param '{name}' (params: {known})")
    for name, f in fields.items():
        if name not in values:
            if not f.optional:
                problems.append(f"missing param '{name}' ({f.type})")
            continue
        problem = check_value(f.type, values[name])
        if problem:
            problems.append(f"'{name}': {problem}")
    return problems


# --- Several blocks --------------------------------------------------------------


class BlockManager:
    """Starts, tracks and stops several blocks by name."""

    def __init__(
        self,
        home: Home,
        *,
        on_event: EventHandler | None = None,
        default_timeout: float = DEFAULT_CALL_TIMEOUT,
    ) -> None:
        self.home = home
        self.on_event = on_event
        self.default_timeout = default_timeout
        self._blocks: dict[str, BlockProcess] = {}

    def __enter__(self) -> BlockManager:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop_all()

    def start(self, manifest: Manifest, folder: Path) -> BlockProcess:
        if manifest.name in self._blocks and self._blocks[manifest.name].running:
            raise BlockError(f"block '{manifest.name}' is already running")
        block = BlockProcess(
            manifest,
            folder,
            self.home.block_data_dir(manifest.name),
            on_event=self.on_event,
            default_timeout=self.default_timeout,
        )
        block.start()
        self._blocks[manifest.name] = block
        return block

    def get(self, name: str) -> BlockProcess:
        try:
            return self._blocks[name]
        except KeyError:
            raise BlockError(f"block '{name}' is not running") from None

    def call(
        self,
        block: str,
        action: str,
        params: Mapping[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        return self.get(block).call(action, params, timeout=timeout)

    @property
    def names(self) -> list[str]:
        return list(self._blocks)

    def stop(self, name: str) -> None:
        self.get(name).stop()
        del self._blocks[name]

    def stop_all(self) -> None:
        for name in list(self._blocks):
            self._blocks.pop(name).stop()
