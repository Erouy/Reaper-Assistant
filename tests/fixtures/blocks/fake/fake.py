"""A test block that speaks the protocol by hand, and can misbehave on purpose.

Flags (added to run.command by the tests):
  --no-handshake     never answer initialize
  --banner           print a non-JSON line to stdout before anything else
  --missing-action   leave 'echo' out of the actions it reports
  --extra-action     report an action the manifest doesn't have
  --bad-spec         refuse initialize with error 1002
  --ignore-shutdown  answer shutdown but keep running, and ignore closed stdin
  --event-after-init emit an event straight after answering initialize
  --crlf             end lines with \\r\\n, like Windows text mode

Each request is handled on its own thread, so a slow 'sleep' doesn't hold up
other calls (lets the tests check that answers are matched by id).
"""

import json
import os
import sys
import threading
import time

flags = set(sys.argv[1:])
out_lock = threading.Lock()
ending = b"\r\n" if "--crlf" in flags else b"\n"


def send(message):
    with out_lock:
        sys.stdout.buffer.write(json.dumps(message).encode("utf-8") + ending)
        sys.stdout.buffer.flush()


def reply(request_id, result):
    send({"jsonrpc": "2.0", "id": request_id, "result": result})


def fail(request_id, code, message, data=None):
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    send({"jsonrpc": "2.0", "id": request_id, "error": error})


def log(text):
    sys.stderr.write(text + "\n")
    sys.stderr.flush()


ACTIONS = ["echo", "sleep", "crash", "garbage", "emit", "fail", "env", "wrong_type", "unknown_id"]


def handle(message):
    request_id, method, params = message.get("id"), message["method"], message.get("params", {})
    if method == "initialize":
        if "--no-handshake" in flags:
            return
        if "--bad-spec" in flags:
            fail(request_id, 1002, "unsupported spec", {"supported": ["1"]})
            return
        actions = list(ACTIONS)
        if "--missing-action" in flags:
            actions.remove("echo")
        if "--extra-action" in flags:
            actions.append("secret")
        reply(request_id, {"spec": "0", "actions": actions, "events": ["ping"]})
        if "--event-after-init" in flags:
            send(
                {
                    "jsonrpc": "2.0",
                    "method": "event",
                    "params": {"name": "ping", "payload": {"n": 0}},
                }
            )
    elif method == "shutdown":
        reply(request_id, None)
        if "--ignore-shutdown" not in flags:
            os._exit(0)
    elif method == "echo":
        reply(request_id, params["value"])
    elif method == "sleep":
        time.sleep(params["seconds"])
        reply(request_id, "slept")
    elif method == "crash":
        log("ERROR about to crash on purpose")
        os._exit(3)
    elif method == "garbage":
        with out_lock:
            sys.stdout.buffer.write(b"hello, this is not json\n")
            sys.stdout.buffer.flush()
    elif method == "emit":
        send({"jsonrpc": "2.0", "method": "event", "params": params})
        reply(request_id, "emitted")
    elif method == "fail":
        fail(request_id, 1000, "it didn't work", {"why": "on purpose"})
    elif method == "env":
        keys = ("REAPER_SPEC", "REAPER_BLOCK", "REAPER_DATA_DIR")
        reply(request_id, {"cwd": os.getcwd(), **{k: os.environ.get(k) for k in keys}})
    elif method == "wrong_type":
        reply(request_id, "a string, not an object")
    elif method == "unknown_id":
        send({"jsonrpc": "2.0", "id": 9999, "result": "who asked?"})
    else:
        fail(request_id, -32601, f"no method {method}")


def main():
    if "--banner" in flags:
        sys.stdout.buffer.write(b"Fake Block v1.0 starting up!\n")
        sys.stdout.buffer.flush()
    log("INFO fake block started")
    for line in sys.stdin.buffer:
        message = json.loads(line)
        threading.Thread(target=handle, args=(message,), daemon=True).start()
    log("INFO stdin closed")
    if "--ignore-shutdown" in flags:
        time.sleep(60)  # pretend to be stuck


main()
