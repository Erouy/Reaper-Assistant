# Writing a Soul Block in Python

The `reaper_sdk` package does the protocol work (docs/spec/protocol.md), so a Python block is just functions. It is installed with Reaper and uses only the standard library, so a block needs nothing else.

## The smallest block

`greeter/main.py`:

```python
from reaper_sdk import action, run

@action
def greet(name: str) -> str:
    return f"Hello, {name}!"

run()
```

`greeter/soul.toml`:

```toml
spec = "0"

[block]
name        = "greeter"
version     = "0.1.0"
description = "Says hello."

[run]
command = ["{python}", "main.py"]

[[actions]]
name        = "greet"
description = "Greet someone by name."
params      = { name = "string" }
returns     = "string"
```

`{python}` is always a Python that has `reaper_sdk` (see the manifest spec). Check the manifest with `uv run python -m reaper.manifest greeter`.

## The API

| | |
|---|---|
| `@action` / `@action(name="...")` | Register a function as an action. Params arrive as keyword arguments, so give optional params a default. The name must match `[[actions]]` in the manifest. |
| `run()` | Serve requests until Reaper says `shutdown`, or stdin closes. Call it last. |
| `emit(event, payload)` | Announce an event (`[[events]]` in the manifest). Works from any thread. Events emitted before the handshake are held until it is done. |
| `ActionError(message, code=1000, data=None)` | Raise it when the action can't do what was asked. Write `message` for a person (or the LLM): what went wrong and how to fix it. |
| `log` | A logger. `log.info(...)` and `log.warning(...)` end up in Reaper's log at the right level. |
| `data_dir()` | The block's own data folder (`REAPER_DATA_DIR`). Write files only here, never into the block's own folder. |

## What the SDK takes care of

- **Return values:** anything JSON can hold, plus `datetime`/`date` (ISO strings), tuples and sets (lists) and `Path` (strings). Return datetimes **with** a time zone (`datetime.now().astimezone()`), so nothing is ambiguous.
- **Errors:** `ActionError` becomes error 1000 (or your code). Any other exception becomes an internal error (-32603), with the traceback in the log. Wrong or missing params become -32602.
- **stdout stays clean:** inside a block, `print()` writes to stderr, i.e. to the log. Only the SDK writes to the real stdout, so a stray print can't break the protocol (which would get the block stopped).
- **Threads:** requests are handled one at a time, in order. Start your own thread for background work, as the `clock` block does for its `minute` event.

## Trying a block by hand

A block is an ordinary program that reads JSON lines, so you can talk to it directly:

```bash
cd greeter
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"spec":"0"}}
{"jsonrpc":"2.0","id":2,"method":"greet","params":{"name":"Sam"}}' | python main.py
```

Outside Reaper, use a `python` that can import `reaper_sdk` (`uv run python` from the Reaper repo).
